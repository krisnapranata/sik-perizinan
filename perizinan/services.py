"""Semua perubahan status permohonan hanya lewat modul ini.

Alur (alur-proses-perizinan.md, mode semi otomatis: setiap perpindahan antar-instansi disertai surat
bertanda tangan yang diunggah pengirim; penerima tercatat sudah membaca saat membuka permohonan):
 1-2  Pemohon mengajukan dan mengunggah berkas                         -> Diajukan
 3-4  DPMPTSP verifikasi kelengkapan; tidak lengkap -> Perlu perbaikan (pemohon kirim ulang)
 5    DPMPTSP mengirim surat permohonan pemanfaatan ruang ke Dinas PUPR -> Verifikasi tata ruang
 6-7  Dinas PUPR cek ulang dokumen dan RTRW:
        sesuai -> surat permohonan PTP ke Kantah ATR/BPN               -> Pertimbangan teknis pertanahan
        perlu perbaikan / revisi lokasi -> Perlu perbaikan
        tidak sesuai -> surat balasan penolakan ke DPMPTSP             -> Validasi akhir (Kadis memutuskan)
 8    Kantah ATR/BPN cek ulang dokumen, surat balasan PTP ke Dinas PUPR  -> Balasan PUPR ke DPMPTSP
        (dokumen perlu perbaikan -> Perlu perbaikan)
 8b   Dinas PUPR surat balasan persetujuan/penolakan ke DPMPTSP        -> Validasi akhir
 9    Kepala Dinas DPMPTSP validasi akhir dan TTE (atau tolak)         -> Terbit / Ditolak
 10   Pemohon mengunduh Surat Izin Non-Berusaha
"""

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone

from akun import demo
from akun.models import Peran
from core.audit import catat
from perizinan import notifikasi
from perizinan.models import (
    Aksi,
    CekDokumenInstansi,
    DataTeknis,
    Dokumen,
    HasilPenilaian,
    IzinTerbit,
    Kanal,
    PenilaianTeknis,
    PenomoranIzin,
    Permohonan,
    RiwayatVerifikasi,
    StatusCek,
    SifatSurat,
    StatusPermohonan,
    Surat,
    TahapPenilaian,
    nomor_registrasi_baru,
)
from perizinan.models import JenisSurat as JS
from perizinan.permissions import (
    bisa_cek_dokumen,
    bisa_cek_dokumen_instansi,
    bisa_nilai,
    bisa_perbaiki,
    bisa_validasi,
    bisa_verifikasi,
)

S = StatusPermohonan


class TransisiTidakValid(Exception):
    """Pesannya aman ditampilkan ke pengguna."""


# (status sekarang, aksi) -> status baru. Keputusan petugas (Diajukan) dan Kepala Dinas
# (Disetujui = menunggu validasi akhir). Penilaian instansi lewat nilai(), TTE lewat terbitkan().
TRANSISI = {
    (S.DIAJUKAN, Aksi.MINTA_PERBAIKAN): S.PERLU_PERBAIKAN,
    (S.DIAJUKAN, Aksi.TERUSKAN): S.PENILAIAN_TEKNIS,
    (S.DIAJUKAN, Aksi.SETUJUI): S.DISETUJUI,
    (S.DIAJUKAN, Aksi.TOLAK): S.DITOLAK,
    (S.DISETUJUI, Aksi.TOLAK): S.DITOLAK,
    (S.DISETUJUI, Aksi.TERBIT): S.TERBIT,
}
# Tahap penilaian instansi menurut status permohonan.
TAHAP_STATUS = {
    S.PENILAIAN_TEKNIS: TahapPenilaian.TATA_RUANG,
    S.KAJIAN_PERTANAHAN: TahapPenilaian.PERTANAHAN,
    S.TANGGAPAN_PUPR: TahapPenilaian.BALASAN,
}
H = HasilPenilaian
HASIL_TAHAP = {
    TahapPenilaian.TATA_RUANG: (H.MEMENUHI, H.REVISI, H.TIDAK_MEMENUHI),
    TahapPenilaian.PERTANAHAN: (H.MEMENUHI, H.TIDAK_MEMENUHI, H.REVISI),
    TahapPenilaian.BALASAN: (H.MEMENUHI, H.TIDAK_MEMENUHI),
}
# Tahap yang memeriksa ulang dokumen pemohon (Dinas PUPR lalu Kantah ATR/BPN).
TAHAP_CEK_DOKUMEN = (TahapPenilaian.TATA_RUANG, TahapPenilaian.PERTANAHAN)
SIFAT_HASIL = {H.MEMENUHI: SifatSurat.PERSETUJUAN, H.TIDAK_MEMENUHI: SifatSurat.PENOLAKAN}


def jenis_surat_keluar(tahap, hasil):
    """Surat yang wajib dilampirkan instansi untuk hasil ini, atau None (kembali ke pemohon)."""
    if hasil == H.REVISI:
        return None
    if tahap == TahapPenilaian.TATA_RUANG:
        return JS.PERMOHONAN_PTP if hasil == H.MEMENUHI else JS.BALASAN_PUPR
    if tahap == TahapPenilaian.PERTANAHAN:
        return JS.BALASAN_PTP
    return JS.BALASAN_PUPR
WAJIB_CATATAN = {Aksi.MINTA_PERBAIKAN, Aksi.TOLAK}
EMAIL_AKSI = {
    Aksi.MINTA_PERBAIKAN: "perlu_perbaikan",
    Aksi.TERUSKAN: "penilaian_teknis",
    Aksi.SETUJUI: "disetujui",
    Aksi.TOLAK: "ditolak",
}


def tahap_penilaian(permohonan):
    """Tahap penilaian instansi yang sedang berjalan, atau None."""
    return TAHAP_STATUS.get(permohonan.status)


def aksi_tersedia(permohonan):
    """Kajian teknis (PUPR lalu ATR/BPN) hanya bila jenis izinnya memerlukan."""
    aksi = [a for (status, a) in TRANSISI if status == permohonan.status and a != Aksi.TERBIT]
    if permohonan.jenis_izin.perlu_kajian_teknis:
        aksi = [a for a in aksi if a != Aksi.SETUJUI]
    else:
        aksi = [a for a in aksi if a != Aksi.TERUSKAN]
    return aksi


def _kunci(permohonan):
    return Permohonan.objects.select_for_update().get(pk=permohonan.pk)


def _pindah(permohonan, aksi, ke_status, pengguna, catatan="", kolom=()):
    dari = permohonan.status
    permohonan.status = ke_status
    permohonan.catatan_terakhir = catatan
    permohonan.save(update_fields=["status", "catatan_terakhir", "diperbarui_pada", *kolom])
    RiwayatVerifikasi.objects.create(
        permohonan=permohonan,
        dari_status=dari,
        ke_status=ke_status,
        aksi=aksi,
        verifikator=pengguna,
        catatan=catatan,
    )
    catat(pengguna, f"permohonan.{aksi}", permohonan, f"{dari} -> {ke_status}")


def buat_permohonan(pemohon, jenis_izin, pengguna):
    if not jenis_izin.aktif:
        raise TransisiTidakValid("Jenis izin ini tidak aktif.")
    kanal = Kanal.MANDIRI if pemohon.user_id == pengguna.pk else Kanal.BERBANTUAN
    for _ in range(5):  # tabrakan nomor acak sangat jarang, tetapi ditangani
        try:
            with transaction.atomic():
                permohonan = Permohonan.objects.create(
                    nomor_registrasi=nomor_registrasi_baru(timezone.localdate()),
                    pemohon=pemohon,
                    jenis_izin=jenis_izin,
                    kanal=kanal,
                    dibuat_oleh=pengguna,
                )
                catat(pengguna, "permohonan.buat", permohonan)
                return permohonan
        except IntegrityError:
            continue
    raise TransisiTidakValid("Gagal membuat nomor registrasi, silakan coba lagi.")


@transaction.atomic
def unggah_dokumen(permohonan, syarat, berkas, pengguna):
    permohonan = _kunci(permohonan)
    if not bisa_perbaiki(pengguna, permohonan):
        raise TransisiTidakValid("Berkas tidak bisa diubah pada status ini.")
    if not permohonan.syarat_berlaku().filter(pk=syarat.pk).exists():
        raise TransisiTidakValid("Syarat ini tidak berlaku untuk permohonan ini.")

    # Berkas lama tidak dihapus dari disk agar jejak pemeriksaan tetap bisa ditelusuri.
    dokumen, _ = Dokumen.objects.update_or_create(
        permohonan=permohonan,
        syarat=syarat,
        defaults={
            "berkas": berkas,
            "status_cek": StatusCek.BELUM,
            "catatan_cek": "",
            "diunggah_oleh": pengguna,
        },
    )
    dokumen.cek_instansi.all().delete()  # berkas baru wajib diperiksa ulang PUPR dan ATR/BPN
    catat(pengguna, "dokumen.unggah", dokumen)
    return dokumen


@transaction.atomic
def simpan_formulir(permohonan, form, pengguna):
    """`form` adalah FormulirForm yang sudah valid untuk `permohonan`."""
    if not bisa_perbaiki(pengguna, _kunci(permohonan)):
        raise TransisiTidakValid("Formulir tidak bisa diubah pada status ini.")
    form.save(commit=False).save(update_fields=[*form.Meta.fields, "diperbarui_pada"])
    catat(pengguna, "permohonan.formulir", permohonan, f"Kolom: {', '.join(form.changed_data)}")
    return permohonan


def kekurangan(permohonan):
    """Daftar alasan permohonan belum bisa dikirim."""
    alasan = []
    if not (permohonan.lokasi_alamat and permohonan.kecamatan_id and permohonan.rencana_kegiatan):
        alasan.append("Formulir lokasi dan rencana kegiatan belum lengkap.")
    terunggah = set(permohonan.dokumen.values_list("syarat_id", flat=True))
    for syarat in permohonan.syarat_berlaku().filter(wajib=True):
        if syarat.pk not in terunggah:
            alasan.append(f"Syarat belum diunggah: {syarat.nama}.")
    return alasan


@transaction.atomic
def kirim(permohonan, pengguna):
    permohonan = _kunci(permohonan)
    if not bisa_perbaiki(pengguna, permohonan):
        raise TransisiTidakValid("Permohonan tidak bisa dikirim pada status ini.")
    alasan = kekurangan(permohonan)
    if alasan:
        raise TransisiTidakValid(" ".join(alasan))
    permohonan.diajukan_pada = timezone.now()  # IZ-10: batas layanan dihitung ulang
    _pindah(permohonan, Aksi.KIRIM, S.DIAJUKAN, pengguna, kolom=["diajukan_pada"])
    notifikasi.kirim_email(permohonan, "diterima")
    return permohonan


def _pastikan_dokumen_sesuai(permohonan):
    """Permohonan hanya maju bila semua dokumen sudah diperiksa dan berstatus Sesuai."""
    if permohonan.dokumen.exclude(status_cek=StatusCek.SESUAI).exists():
        raise TransisiTidakValid("Semua dokumen harus berstatus Sesuai terlebih dahulu.")


@transaction.atomic
def proses(permohonan, aksi, pengguna, catatan="", instansi=None, surat=None):
    """Keputusan petugas pada verifikasi administrasi, atau penolakan oleh Kepala Dinas."""
    permohonan = _kunci(permohonan)
    catatan = catatan.strip()
    if not (bisa_verifikasi(pengguna, permohonan) or bisa_validasi(pengguna, permohonan)):
        raise TransisiTidakValid("Anda tidak berwenang memproses permohonan pada tahap ini.")
    if aksi not in aksi_tersedia(permohonan):
        raise TransisiTidakValid("Aksi tidak tersedia pada tahap ini.")
    if aksi in WAJIB_CATATAN and not catatan:
        raise TransisiTidakValid("Catatan wajib diisi.")

    kolom = []
    if aksi in (Aksi.TERUSKAN, Aksi.SETUJUI):
        _pastikan_dokumen_sesuai(permohonan)
    if aksi == Aksi.TERUSKAN:
        instansi = instansi or permohonan.jenis_izin.instansi
        if instansi is None or not instansi.aktif:
            raise TransisiTidakValid("Pilih instansi teknis tujuan.")
        permohonan.instansi_penilai = instansi
        kolom.append("instansi_penilai")
        catatan = catatan or f"Berkas lengkap, surat permohonan dikirim ke {instansi.nama}."
        _buat_surat(permohonan, JS.PERMOHONAN_PUPR, SifatSurat.PERMOHONAN, None, instansi, surat, pengguna)

    _pindah(permohonan, aksi, TRANSISI[(permohonan.status, aksi)], pengguna, catatan, kolom)
    notifikasi.kirim_email(permohonan, EMAIL_AKSI[aksi])
    if aksi == Aksi.TERUSKAN:
        notifikasi.kabari_instansi(permohonan)
    if aksi == Aksi.SETUJUI:
        notifikasi.kabari_pimpinan(permohonan)
    if aksi == Aksi.TOLAK:
        _catat_ke_database(permohonan, pengguna)
    return permohonan


def _buat_surat(permohonan, jenis, sifat, dari, ke, isian, pengguna):
    """isian: {"nomor", "tanggal", "perihal", "berkas"}; berkas = surat bertanda tangan (semi otomatis)."""
    isian = isian or {}
    kurang = [label for kunci, label in (("nomor", "nomor surat"), ("tanggal", "tanggal surat"),
                                         ("berkas", "berkas surat bertanda tangan")) if not isian.get(kunci)]
    if kurang:
        raise TransisiTidakValid(f"Lampirkan surat: {', '.join(kurang)} wajib diisi.")
    surat = Surat.objects.create(
        permohonan=permohonan, jenis=jenis, sifat=sifat, dari_instansi=dari, ke_instansi=ke,
        nomor=isian["nomor"].strip(), tanggal=isian["tanggal"],
        perihal=(isian.get("perihal") or "").strip() or JS(jenis).label,
        berkas=isian["berkas"], dikirim_oleh=pengguna,
    )
    catat(pengguna, "surat.kirim", surat, f"{surat.nama_pengirim} -> {surat.nama_penerima}")
    return surat


def penerima_surat(pengguna, surat):
    """Pengguna ini termasuk pihak penerima surat (instansinya, atau DPMPTSP bila tujuan kosong)."""
    if surat.ke_instansi_id:
        return pengguna.peran == Peran.INSTANSI and pengguna.instansi_id == surat.ke_instansi_id
    return pengguna.peran in (Peran.PETUGAS, Peran.PIMPINAN)


def tandai_dibaca(permohonan, pengguna):
    """Surat yang belum dibaca dan ditujukan ke pihak pengguna ini ditandai dibaca sekarang."""
    terbaca = []
    for surat in permohonan.surat.filter(dibaca_pada__isnull=True):
        if penerima_surat(pengguna, surat):
            surat.dibaca_oleh = pengguna
            surat.dibaca_pada = timezone.now()
            surat.save(update_fields=["dibaca_oleh", "dibaca_pada"])
            catat(pengguna, "surat.dibaca", surat)
            terbaca.append(surat)
    return terbaca


@transaction.atomic
def cek_dokumen_instansi(dokumen, status_cek, pengguna, catatan=""):
    """Dinas PUPR dan Kantah ATR/BPN memeriksa ulang setiap dokumen pemohon."""
    permohonan = _kunci(dokumen.permohonan)
    if not bisa_cek_dokumen_instansi(pengguna, permohonan):
        raise TransisiTidakValid("Anda tidak berwenang memeriksa dokumen pada tahap ini.")
    if status_cek not in (StatusCek.SESUAI, StatusCek.TIDAK_SESUAI):
        raise TransisiTidakValid("Status cek tidak valid.")
    if status_cek == StatusCek.TIDAK_SESUAI and not catatan.strip():
        raise TransisiTidakValid("Tulis catatan agar pemohon tahu apa yang harus diperbaiki.")
    cek, _ = CekDokumenInstansi.objects.update_or_create(
        dokumen=dokumen, instansi=pengguna.instansi,
        defaults={"status": status_cek, "catatan": catatan.strip(), "diperiksa_oleh": pengguna},
    )
    catat(pengguna, "dokumen.cek_instansi", dokumen, f"{pengguna.instansi}: {status_cek}")
    return cek


def dokumen_belum_sesuai(permohonan, instansi):
    """Dokumen yang belum diperiksa instansi ini atau ditandai tidak sesuai."""
    sesuai = set(CekDokumenInstansi.objects.filter(
        dokumen__permohonan=permohonan, instansi=instansi, status=StatusCek.SESUAI
    ).values_list("dokumen_id", flat=True))
    return [d for d in permohonan.dokumen.select_related("syarat") if d.pk not in sesuai]


@transaction.atomic
def cek_dokumen(dokumen, status_cek, pengguna, catatan=""):
    """IZ-04 / PRD 6.3: catatan per dokumen agar pemohon tahu persis yang harus diperbaiki."""
    permohonan = _kunci(dokumen.permohonan)
    if not bisa_cek_dokumen(pengguna, permohonan):
        raise TransisiTidakValid("Anda tidak berwenang memeriksa dokumen pada tahap ini.")
    if status_cek not in (StatusCek.SESUAI, StatusCek.TIDAK_SESUAI):
        raise TransisiTidakValid("Status cek tidak valid.")
    if status_cek == StatusCek.TIDAK_SESUAI and not catatan.strip():
        raise TransisiTidakValid("Tulis catatan agar pemohon tahu apa yang harus diperbaiki.")
    dokumen.status_cek = status_cek
    dokumen.catatan_cek = catatan.strip()
    dokumen.save(update_fields=["status_cek", "catatan_cek"])
    catat(pengguna, "dokumen.cek", dokumen, status_cek)
    return dokumen


def _simpan_data_teknis(permohonan, isian):
    """Perbarui data teknis dokumen izin (format PKKPR). Isian: {nama kolom DataTeknis: nilai}."""
    if not isian:
        return
    data, _ = DataTeknis.objects.get_or_create(permohonan=permohonan)
    for kolom, nilai_kolom in isian.items():
        setattr(data, kolom, nilai_kolom)
    data.save()


@transaction.atomic
def nilai(permohonan, pengguna, hasil, rekomendasi, berkas=None, instansi_lanjut=None, data_teknis=None,
          surat=None):
    """Kajian instansi teknis. `surat` = isian surat keluar (lihat _buat_surat), wajib kecuali hasil REVISI.

    Dinas PUPR (tata ruang): sesuai -> surat permohonan PTP ke Kantah ATR/BPN; perlu perbaikan/revisi
    lokasi -> kembali ke pemohon; tidak sesuai -> surat balasan penolakan ke DPMPTSP (Kadis memutuskan).
    Kantah ATR/BPN (PTP): surat balasan (setuju/tolak) ke Dinas PUPR; dokumen salah -> ke pemohon.
    Dinas PUPR (balasan): surat balasan persetujuan/penolakan ke DPMPTSP -> validasi akhir Kepala Dinas.
    """
    permohonan = _kunci(permohonan)
    rekomendasi = (rekomendasi or "").strip()
    if not bisa_nilai(pengguna, permohonan):
        raise TransisiTidakValid("Anda tidak berwenang menilai permohonan ini.")
    tahap = TAHAP_STATUS[permohonan.status]
    if hasil not in HASIL_TAHAP[tahap]:
        raise TransisiTidakValid("Hasil penilaian tidak valid untuk tahap ini.")
    if not rekomendasi:
        raise TransisiTidakValid("Rekomendasi atau alasan wajib diisi.")
    if tahap in TAHAP_CEK_DOKUMEN and hasil == H.MEMENUHI:
        belum = dokumen_belum_sesuai(permohonan, pengguna.instansi)
        if belum:
            raise TransisiTidakValid(
                "Periksa ulang semua dokumen pemohon dan tandai Sesuai terlebih dahulu "
                f"({', '.join(d.syarat.nama for d in belum)}). Bila ada yang salah, kembalikan ke pemohon."
            )

    kolom = []
    jenis_surat = jenis_surat_keluar(tahap, hasil)
    ke_instansi = None  # None = DPMPTSP
    if tahap == TahapPenilaian.TATA_RUANG:
        if hasil == H.MEMENUHI:
            tujuan = instansi_lanjut or permohonan.jenis_izin.instansi_pertanahan
            if tujuan is None or not tujuan.aktif:
                raise TransisiTidakValid("Pilih Kantah ATR/BPN tujuan Pertimbangan Teknis Pertanahan.")
            if tujuan.pk == pengguna.instansi_id:
                raise TransisiTidakValid("PTP harus diteruskan ke instansi lain (Kantah ATR/BPN).")
            permohonan.instansi_penilai = ke_instansi = tujuan
            kolom.append("instansi_penilai")
            aksi, ke, email = Aksi.SESUAI_TATA_RUANG, S.KAJIAN_PERTANAHAN, "pertanahan"
        elif hasil == H.REVISI:
            aksi, ke, email = Aksi.REVISI_LOKASI, S.PERLU_PERBAIKAN, "perlu_perbaikan"
        else:
            aksi, ke, email = Aksi.TOLAK_TATA_RUANG, S.DISETUJUI, "disetujui"
    elif tahap == TahapPenilaian.PERTANAHAN:
        if hasil == H.REVISI:
            aksi, ke, email = Aksi.KEMBALIKAN_INSTANSI, S.PERLU_PERBAIKAN, "perlu_perbaikan"
        else:
            pupr = permohonan.penilaian.filter(tahap=TahapPenilaian.TATA_RUANG).last()
            if pupr is None:
                raise TransisiTidakValid("Kajian tata ruang Dinas PUPR tidak ditemukan.")
            permohonan.instansi_penilai = ke_instansi = pupr.instansi
            kolom.append("instansi_penilai")
            aksi, ke, email = Aksi.HASIL_PTP, S.TANGGAPAN_PUPR, None
    else:
        aksi, ke, email = Aksi.BALASAN_PUPR, S.DISETUJUI, "disetujui"

    _simpan_data_teknis(permohonan, data_teknis)
    if jenis_surat:
        _buat_surat(permohonan, jenis_surat, SifatSurat.PERMOHONAN if jenis_surat == JS.PERMOHONAN_PTP
                    else SIFAT_HASIL[hasil], pengguna.instansi, ke_instansi, surat, pengguna)
    PenilaianTeknis.objects.create(
        permohonan=permohonan,
        instansi=pengguna.instansi,
        penilai=pengguna,
        tahap=tahap,
        hasil=hasil,
        rekomendasi=rekomendasi,
        berkas=berkas or "",
    )
    _pindah(permohonan, aksi, ke, pengguna, rekomendasi, kolom)
    if email:
        notifikasi.kirim_email(permohonan, email)
    if ke in (S.KAJIAN_PERTANAHAN, S.TANGGAPAN_PUPR):
        notifikasi.kabari_instansi(permohonan)
    elif ke == S.DISETUJUI:
        notifikasi.kabari_pimpinan(permohonan)
    return permohonan


def _nomor_izin_baru(jenis_izin, tanggal):
    """IZ-06: nomor urut per jenis per tahun, dikunci agar dua penerbitan tidak dapat nomor sama."""
    nomor, _ = PenomoranIzin.objects.get_or_create(jenis_izin=jenis_izin, tahun=tanggal.year)
    nomor = PenomoranIzin.objects.select_for_update().get(pk=nomor.pk)
    nomor.terakhir += 1
    nomor.save(update_fields=["terakhir"])
    return (jenis_izin.format_nomor or settings.FORMAT_NOMOR_IZIN).format(
        urut=nomor.terakhir, kode=jenis_izin.kode or "IZIN", tahun=tanggal.year,
        bulan=tanggal.month,
    )


@transaction.atomic
def terbitkan(permohonan, pengguna, berkas_ttd=None, data_akhir=None):
    """Langkah 9: validasi akhir dan TTE Kepala Dinas. Nomor izin otomatis, dokumen ber-QR."""
    from perizinan.dokumen_izin import buat_pdf

    permohonan = _kunci(permohonan)
    if not bisa_validasi(pengguna, permohonan):
        raise TransisiTidakValid(
            "Izin hanya bisa divalidasi dan ditandatangani Kepala Dinas setelah hasil kajian diterima."
        )
    _simpan_data_teknis(permohonan, data_akhir)
    tanggal = timezone.localdate()
    izin = IzinTerbit(
        permohonan=permohonan,
        # Izin dari data demo tidak memakai urutan nomor resmi (lihat akun/demo.py).
        nomor_izin=(
            demo.nomor_izin_demo(permohonan)
            if demo.adalah_permohonan_demo(permohonan)
            else _nomor_izin_baru(permohonan.jenis_izin, tanggal)
        ),
        tanggal_terbit=tanggal,
        ditandatangani_oleh=pengguna,
    )
    izin.berkas.save("izin.pdf", ContentFile(buat_pdf(izin)), save=False)
    if berkas_ttd:
        izin.berkas_ttd = berkas_ttd
    izin.save()
    _pindah(permohonan, Aksi.TERBIT, S.TERBIT, pengguna,
            f"Divalidasi dan ditandatangani secara elektronik. Nomor izin {izin.nomor_izin}.")
    notifikasi.kirim_email(permohonan, "terbit")
    _catat_ke_database(permohonan, pengguna, izin)
    return permohonan


@transaction.atomic
def ganti_dokumen_izin(permohonan, berkas, pengguna):
    izin = IzinTerbit.objects.select_for_update().get(permohonan=permohonan)
    izin.berkas_ttd = berkas
    izin.save(update_fields=["berkas_ttd"])
    catat(pengguna, "izin.unggah_ttd", izin)
    return izin


def _nama_instansi_penilai(permohonan):
    """Semua instansi yang menilai (mis. Dinas PUPR lalu Kantah ATR/BPN), urut waktu."""
    nama = []
    for n in permohonan.penilaian.select_related("instansi").order_by("waktu", "id"):
        if n.instansi.nama not in nama:
            nama.append(n.instansi.nama)
    if not nama and permohonan.instansi_penilai:
        nama.append(permohonan.instansi_penilai.nama)
    return ", ".join(nama)[:120]


def _catat_ke_database(permohonan, pengguna, izin=None):
    """PRD 5.2: permohonan yang selesai di Modul 2 otomatis masuk Database NonOSS."""
    from basisdata.models import IzinNonOSS, JenisIzinNonOSS, Kelurahan, StatusNonOSS

    if permohonan.kecamatan_id is None:
        return None  # permohonan dari alur lama tanpa data lokasi
    jenis, _ = JenisIzinNonOSS.objects.get_or_create(nama=permohonan.jenis_izin.nama)
    kelurahan = None
    if permohonan.kelurahan_nama and permohonan.kecamatan_id:
        nama = " ".join(permohonan.kelurahan_nama.split())
        kelurahan = Kelurahan.objects.filter(
            kecamatan_id=permohonan.kecamatan_id, nama__iexact=nama
        ).first() or Kelurahan.objects.create(kecamatan_id=permohonan.kecamatan_id,
                                              nama=nama.title())
    riwayat_kirim = permohonan.riwayat.filter(aksi=Aksi.KIRIM).order_by("waktu").first()
    tanggal_permohonan = (
        timezone.localtime(riwayat_kirim.waktu).date() if riwayat_kirim else timezone.localdate()
    )
    data = {
        "jenis": jenis,
        "nomor_izin": izin.nomor_izin if izin else None,
        "nama_pemohon": permohonan.pemohon.nama,
        "nik": permohonan.pemohon.nik,
        "tanggal_permohonan": tanggal_permohonan,
        "tanggal_terbit": izin.tanggal_terbit if izin else None,
        "alamat_objek": permohonan.lokasi_alamat,
        "kecamatan_id": permohonan.kecamatan_id,
        "kelurahan": kelurahan,
        "status": StatusNonOSS.TERBIT if izin else StatusNonOSS.DITOLAK,
        "instansi_teknis": _nama_instansi_penilai(permohonan),
        "dokumen": izin.berkas_unduhan.name if izin else "",
    }
    catatan, dibuat = IzinNonOSS.objects.update_or_create(
        permohonan=permohonan, defaults={**data, "dibuat_oleh": pengguna}
    )
    catat(pengguna, "database.nonoss_tambah" if dibuat else "database.nonoss_ubah", catatan,
          f"Otomatis dari permohonan {permohonan.nomor_registrasi}")
    return catatan


def antrean(pengguna):
    """Permohonan yang menunggu tindakan pengguna, yang paling lama menunggu di atas."""
    qs = Permohonan.objects.select_related("pemohon", "jenis_izin", "kecamatan")
    if pengguna.peran == Peran.PETUGAS:
        qs = qs.filter(status=S.DIAJUKAN)
    elif pengguna.peran == Peran.INSTANSI and pengguna.instansi_id:
        qs = qs.filter(
            status__in=[S.PENILAIAN_TEKNIS, S.KAJIAN_PERTANAHAN, S.TANGGAPAN_PUPR],
            instansi_penilai_id=pengguna.instansi_id,
        )
    elif pengguna.peran == Peran.PIMPINAN:
        qs = qs.filter(status=S.DISETUJUI)
    else:
        return qs.none()
    return qs.order_by("diajukan_pada", "diperbarui_pada")
