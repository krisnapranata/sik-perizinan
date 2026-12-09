"""Modul 2 PRD PANDU LOTIM: pengajuan izin nonberusaha (KKPR) online."""

import secrets
import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from akun.models import Instansi, Pemohon, TipePemohon
from core.models import CatatanTetap
from core.validators import validasi_berkas


class Kanal(models.TextChoices):
    MANDIRI = "mandiri", "Mandiri"
    BERBANTUAN = "berbantuan", "Berbantuan"


class StatusPermohonan(models.TextChoices):
    """PRD 6.1."""

    DRAF = "draf", "Draf"
    DIAJUKAN = "diajukan", "Diajukan"
    PERLU_PERBAIKAN = "perlu_perbaikan", "Perlu perbaikan"
    # Nilai lama dipertahankan agar data dan riwayat yang ada tetap berlaku; labelnya mengikuti
    # alur proses perizinan terbaru (alur-proses-perizinan.md).
    PENILAIAN_TEKNIS = "penilaian_teknis", "Verifikasi tata ruang"
    KAJIAN_PERTANAHAN = "kajian_pertanahan", "Pertimbangan teknis pertanahan"
    TANGGAPAN_PUPR = "tanggapan_pupr", "Balasan PUPR ke DPMPTSP"
    DISETUJUI = "disetujui", "Validasi akhir"
    DITOLAK = "ditolak", "Ditolak"
    TERBIT = "terbit", "Terbit"


class Aksi(models.TextChoices):
    KIRIM = "kirim", "Kirim"
    MINTA_PERBAIKAN = "minta_perbaikan", "Minta perbaikan"
    TERUSKAN = "teruskan", "Lengkap, surat permohonan ke Dinas PUPR"
    SETUJUI = "setujui", "Lengkap, teruskan ke Kepala Dinas"
    TOLAK = "tolak", "Tolak"
    # Dinas PUPR: verifikasi kesesuaian tata ruang (RTRW).
    SESUAI_TATA_RUANG = "sesuai_tata_ruang", "Sesuai tata ruang, surat permohonan PTP ke ATR/BPN"
    REVISI_LOKASI = "revisi_lokasi", "Minta perbaikan / revisi rencana lokasi"
    TOLAK_TATA_RUANG = "tolak_tata_ruang", "Tidak sesuai tata ruang, balasan penolakan ke DPMPTSP"
    # Kantah ATR/BPN: Pertimbangan Teknis Pertanahan, balasan ke Dinas PUPR.
    HASIL_PTP = "hasil_ptp", "Balasan PTP ke Dinas PUPR"
    KEMBALIKAN_INSTANSI = "kembali_instansi", "Dokumen perlu perbaikan"
    # Dinas PUPR: balasan (persetujuan/penolakan) ke DPMPTSP setelah PTP.
    BALASAN_PUPR = "balasan_pupr", "Balasan PUPR ke DPMPTSP"
    # Kepala Dinas DPMPTSP: validasi akhir dan tanda tangan elektronik.
    TERBIT = "terbit", "Validasi dan TTE, izin terbit"
    # Alur sebelumnya (satu penilaian instansi); tetap ada agar riwayat lama terbaca.
    MEMENUHI = "memenuhi", "Rekomendasi: memenuhi"
    TIDAK_MEMENUHI = "tidak_memenuhi", "Rekomendasi: tidak memenuhi"


# Riwayat tidak pernah diubah (jejak audit). Nilai dari alur lama (sebelum PRD PANDU LOTIM)
# tetap disimpan apa adanya; label ini hanya agar riwayat lama tetap terbaca.
_STATUS_LAMA = [
    ("verifikasi_kasi", "Verifikasi Kasi"),
    ("verifikasi_kabid", "Verifikasi Kabid"),
    ("verifikasi_kadis", "Verifikasi Kadis"),
    ("dikembalikan", "Dikembalikan"),
    ("komitmen_ditolak", "Komitmen Ditolak"),
]
_AKSI_LAMA = [
    ("mulai", "Mulai verifikasi"),
    ("kembalikan", "Kembalikan"),
    ("komitmen_ditolak", "Komitmen Ditolak"),
]
STATUS_RIWAYAT = StatusPermohonan.choices + _STATUS_LAMA
AKSI_RIWAYAT = Aksi.choices + _AKSI_LAMA


class StatusCek(models.TextChoices):
    BELUM = "belum", "Belum dicek"
    SESUAI = "sesuai", "Sesuai"
    TIDAK_SESUAI = "tidak_sesuai", "Tidak Sesuai"


class BerlakuUntuk(models.TextChoices):
    SEMUA = "semua", "Semua pemohon"
    PERORANGAN = TipePemohon.PERORANGAN.value, "Perorangan"
    BADAN_HUKUM = TipePemohon.BADAN_HUKUM.value, "Badan Hukum"


class FormatDokumen(models.TextChoices):
    UMUM = "umum", "Umum (satu halaman)"
    PKKPR = "pkkpr", "PKKPR Nonberusaha (dengan lampiran)"


class JenisIzin(models.Model):
    """Katalog jenis izin nonberusaha (PRD IZ-02). Dikelola Admin Sistem."""

    nama = models.CharField("nama", max_length=120, unique=True)
    kode = models.CharField(
        "kode nomor izin",
        max_length=20,
        blank=True,
        help_text="Dipakai di nomor izin otomatis, mis. KKPR-NB.",
    )
    keterangan = models.TextField(
        "keterangan", blank=True, help_text="Penjelasan singkat untuk pemohon di katalog izin."
    )
    perlu_kajian_teknis = models.BooleanField(
        "perlu penilaian instansi teknis",
        default=False,
        help_text="Bila dicentang, petugas wajib meneruskan permohonan ke instansi teknis.",
    )
    instansi = models.ForeignKey(
        Instansi,
        verbose_name="instansi teknis bawaan",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="jenis_izin",
    )
    instansi_pertanahan = models.ForeignKey(
        Instansi,
        verbose_name="kantor pertanahan (PTP) bawaan",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="jenis_izin_ptp",
        help_text="Kantah ATR/BPN tujuan Pertimbangan Teknis Pertanahan setelah Dinas PUPR "
        "menyatakan lokasi sesuai tata ruang.",
    )
    sla_hari = models.PositiveSmallIntegerField(
        "batas waktu layanan (hari)",
        default=14,
        help_text="Dihitung sejak permohonan terakhir diajukan. Dipakai untuk pengingat SLA.",
    )
    aktif = models.BooleanField("aktif", default=True)
    urutan = models.PositiveSmallIntegerField("urutan", default=0)

    # Dokumen izin yang dicetak sistem (perizinan/dokumen_izin.py). Teks tetap diatur Admin Sistem.
    format_dokumen = models.CharField(
        "format dokumen izin", max_length=10, choices=FormatDokumen, default=FormatDokumen.UMUM
    )
    format_nomor = models.CharField(
        "format nomor izin",
        max_length=80,
        blank=True,
        help_text="Kosongkan untuk memakai format bawaan server. Isian: {urut}, {kode}, {tahun}, "
        "{bulan}; mis. 500.16.7.4/{urut}/PM/{bulan:02d}/{tahun}.",
    )
    judul_dokumen = models.TextField(
        "judul dokumen", blank=True, help_text="Satu baris per baris judul. Kosong: nama jenis izin."
    )
    dasar_hukum = models.TextField(
        "paragraf pembuka / dasar hukum",
        blank=True,
        help_text="Kalimat sebelum data pemohon, mis. \"Berdasarkan Undang-Undang ... kepada:\"",
    )
    pertimbangan = models.TextField(
        "dengan mempertimbangkan",
        blank=True,
        help_text="Satu butir per baris. Nomor/tanggal PTP dan FPR ditambahkan otomatis.",
    )
    ketentuan_lainnya = models.TextField("ketentuan lainnya", blank=True, help_text="Satu butir per baris.")
    jabatan_penandatangan = models.TextField(
        "jabatan penandatangan",
        blank=True,
        help_text="Satu baris per baris, mis. a.n Bupati Lombok Timur. Kosong: bawaan server.",
    )
    tembusan = models.TextField("tembusan", blank=True, help_text="Satu instansi per baris.")
    sumber_data_peta = models.TextField(
        "sumber data peta", blank=True, help_text="Dicetak di bawah peta lampiran."
    )

    class Meta:
        verbose_name = "jenis izin"
        verbose_name_plural = "jenis izin"
        ordering = ["urutan", "nama"]

    def __str__(self):
        return self.nama


class SyaratIzin(models.Model):
    jenis_izin = models.ForeignKey(
        JenisIzin, verbose_name="jenis izin", on_delete=models.PROTECT, related_name="syarat"
    )
    nama = models.CharField("nama syarat", max_length=150)
    keterangan = models.CharField("keterangan", max_length=255, blank=True)
    wajib = models.BooleanField("wajib", default=True)
    berlaku_untuk = models.CharField(
        "berlaku untuk", max_length=12, choices=BerlakuUntuk, default=BerlakuUntuk.SEMUA
    )
    aktif = models.BooleanField("aktif", default=True)
    urutan = models.PositiveSmallIntegerField("urutan", default=0)

    class Meta:
        verbose_name = "syarat izin"
        verbose_name_plural = "syarat izin"
        ordering = ["urutan", "id"]
        constraints = [
            models.UniqueConstraint(fields=["jenis_izin", "nama"], name="syarat_unik_per_izin")
        ]

    def __str__(self):
        return self.nama


# Tanpa huruf/angka yang mirip (0/O, 1/I/L) agar mudah dibacakan di loket.
ABJAD_NOMOR = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def nomor_registrasi_baru(tanggal):
    """Akhiran acak: cek status publik tidak bisa ditelusuri dengan menebak nomor urut."""
    acak = "".join(secrets.choice(ABJAD_NOMOR) for _ in range(8))
    return f"SIK-{tanggal:%Y%m%d}-{acak}"


def lokasi_komitmen(permohonan, nama_berkas):
    """Tidak dipakai lagi; tetap ada karena dirujuk migrasi lama."""
    return f"komitmen/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


class Permohonan(models.Model):
    nomor_registrasi = models.CharField("nomor registrasi", max_length=24, unique=True)
    pemohon = models.ForeignKey(
        Pemohon, verbose_name="pemohon", on_delete=models.PROTECT, related_name="permohonan"
    )
    jenis_izin = models.ForeignKey(
        JenisIzin, verbose_name="jenis izin", on_delete=models.PROTECT, related_name="permohonan"
    )
    kanal = models.CharField("kanal", max_length=12, choices=Kanal, default=Kanal.MANDIRI)
    status = models.CharField(
        "status",
        max_length=20,
        choices=StatusPermohonan,
        default=StatusPermohonan.DRAF,
        db_index=True,
    )

    # Data formulir: lokasi objek perizinan (dipakai juga di Database NonOSS).
    lokasi_alamat = models.TextField("alamat lokasi objek", blank=True)
    kecamatan = models.ForeignKey(
        "basisdata.Kecamatan",
        verbose_name="kecamatan",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="permohonan",
    )
    kelurahan_nama = models.CharField("kelurahan/desa", max_length=80, blank=True)
    luas_tanah = models.DecimalField(
        "luas tanah (m²)", max_digits=14, decimal_places=2, null=True, blank=True
    )
    rencana_kegiatan = models.TextField("rencana kegiatan / pemanfaatan ruang", blank=True)
    koordinat = models.CharField(
        "titik koordinat", max_length=60, blank=True, help_text="Contoh: -8.6512, 116.5321"
    )
    # Surat permohonan dari pemohon (dirujuk di surat DPMPTSP ke Dinas PUPR).
    selaku = models.CharField(
        "selaku (jabatan)", max_length=200, blank=True,
        help_text="Mis. Kepala Dinas PUPR Provinsi NTB. Kosongkan untuk pemohon perorangan.",
    )
    nomor_surat_pemohon = models.CharField("nomor surat permohonan pemohon", max_length=120, blank=True)
    tanggal_surat_pemohon = models.DateField("tanggal surat permohonan pemohon", null=True, blank=True)
    bertindak_atas_nama = models.CharField(
        "bertindak untuk dan atas nama",
        max_length=200,
        blank=True,
        help_text="Isi bila pemohon mewakili instansi/badan, mis. PEMERINTAH KABUPATEN LOMBOK TIMUR.",
    )
    ketinggian_min = models.CharField("ketinggian minimal yang dimohon", max_length=30, blank=True)
    ketinggian_maks = models.CharField("ketinggian maksimal yang dimohon", max_length=30, blank=True)
    ada_rencana_teknis = models.BooleanField(
        "ada rencana teknis bangunan dan/atau rencana induk kawasan", default=False
    )

    instansi_penilai = models.ForeignKey(
        Instansi,
        verbose_name="instansi teknis penilai",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="permohonan",
    )
    dibuat_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="dibuat oleh",
        on_delete=models.PROTECT,
        related_name="+",
    )
    dibuat_pada = models.DateTimeField("dibuat pada", auto_now_add=True, db_index=True)
    diajukan_pada = models.DateTimeField("terakhir diajukan", null=True, blank=True)
    diperbarui_pada = models.DateTimeField("diperbarui pada", auto_now=True)
    catatan_terakhir = models.TextField("catatan terakhir", blank=True)

    class Meta:
        verbose_name = "permohonan"
        verbose_name_plural = "permohonan"
        ordering = ["-dibuat_pada"]

    def __str__(self):
        return self.nomor_registrasi

    @property
    def bisa_diperbaiki(self):
        return self.status in (StatusPermohonan.DRAF, StatusPermohonan.PERLU_PERBAIKAN)

    @property
    def batas_layanan(self):
        """IZ-10: batas waktu layanan, dihitung sejak pengajuan terakhir."""
        if self.diajukan_pada is None:
            return None
        from datetime import timedelta

        return self.diajukan_pada + timedelta(days=self.jenis_izin.sla_hari)

    def syarat_berlaku(self):
        return self.jenis_izin.syarat.filter(
            aktif=True, berlaku_untuk__in=[BerlakuUntuk.SEMUA, self.pemohon.tipe]
        )


def lokasi_dokumen(dokumen, nama_berkas):
    return f"syarat/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


class Dokumen(models.Model):
    permohonan = models.ForeignKey(
        Permohonan, verbose_name="permohonan", on_delete=models.PROTECT, related_name="dokumen"
    )
    syarat = models.ForeignKey(
        SyaratIzin, verbose_name="syarat", on_delete=models.PROTECT, related_name="+"
    )
    berkas = models.FileField("berkas", upload_to=lokasi_dokumen, validators=[validasi_berkas])
    status_cek = models.CharField(
        "status cek", max_length=14, choices=StatusCek, default=StatusCek.BELUM
    )
    catatan_cek = models.CharField("catatan cek", max_length=255, blank=True)
    diunggah_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="diunggah oleh",
        on_delete=models.PROTECT,
        related_name="+",
    )
    diunggah_pada = models.DateTimeField("diunggah pada", auto_now=True)

    class Meta:
        verbose_name = "dokumen"
        verbose_name_plural = "dokumen"
        constraints = [
            models.UniqueConstraint(fields=["permohonan", "syarat"], name="dokumen_unik_per_syarat")
        ]

    def __str__(self):
        return f"{self.permohonan} - {self.syarat}"


class RiwayatVerifikasi(CatatanTetap):
    permohonan = models.ForeignKey(
        Permohonan, verbose_name="permohonan", on_delete=models.PROTECT, related_name="riwayat"
    )
    dari_status = models.CharField("tahap", max_length=20, choices=STATUS_RIWAYAT)
    ke_status = models.CharField("status baru", max_length=20, choices=STATUS_RIWAYAT)
    aksi = models.CharField("aksi", max_length=20, choices=AKSI_RIWAYAT)
    verifikator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="pengguna",
        on_delete=models.PROTECT,
        related_name="+",
    )
    catatan = models.TextField("catatan", blank=True)
    waktu = models.DateTimeField("waktu", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "riwayat verifikasi"
        verbose_name_plural = "riwayat verifikasi"
        ordering = ["waktu", "id"]

    def __str__(self):
        return f"{self.permohonan_id}: {self.dari_status} -> {self.ke_status}"


class HasilPenilaian(models.TextChoices):
    MEMENUHI = "memenuhi", "Memenuhi"
    TIDAK_MEMENUHI = "tidak_memenuhi", "Tidak memenuhi"
    REVISI = "revisi", "Perlu revisi rencana lokasi"


class TahapPenilaian(models.TextChoices):
    TATA_RUANG = "tata_ruang", "Verifikasi tata ruang (RTRW)"
    PERTANAHAN = "pertanahan", "Pertimbangan Teknis Pertanahan (PTP)"
    BALASAN = "balasan", "Balasan Dinas PUPR ke DPMPTSP"


def lokasi_rekomendasi(penilaian, nama_berkas):
    return f"rekomendasi/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


class PenilaianTeknis(CatatanTetap):
    """IZ-05: hasil penilaian dan rekomendasi instansi teknis. Tidak bisa diubah."""

    permohonan = models.ForeignKey(
        Permohonan, verbose_name="permohonan", on_delete=models.PROTECT, related_name="penilaian"
    )
    instansi = models.ForeignKey(
        Instansi, verbose_name="instansi", on_delete=models.PROTECT, related_name="penilaian"
    )
    penilai = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="penilai", on_delete=models.PROTECT, related_name="+"
    )
    tahap = models.CharField(
        "tahap", max_length=12, choices=TahapPenilaian, default=TahapPenilaian.TATA_RUANG
    )
    hasil = models.CharField("hasil", max_length=16, choices=HasilPenilaian)
    rekomendasi = models.TextField("rekomendasi / alasan")
    berkas = models.FileField(
        "berkas rekomendasi",
        upload_to=lokasi_rekomendasi,
        blank=True,
        validators=[validasi_berkas],
    )
    waktu = models.DateTimeField("waktu", auto_now_add=True)

    class Meta:
        verbose_name = "penilaian teknis"
        verbose_name_plural = "penilaian teknis"
        ordering = ["waktu", "id"]

    def __str__(self):
        return f"{self.permohonan} — {self.instansi}: {self.get_hasil_display()}"


class Keputusan(models.TextChoices):
    SELURUHNYA = "seluruhnya", "Disetujui seluruhnya"
    SEBAGIAN = "sebagian", "Disetujui sebagian"


def lokasi_peta(data, nama_berkas):
    return f"peta/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


def validasi_peta(berkas):
    validasi_berkas(berkas)
    if Path(berkas.name).suffix.lower() == ".pdf":
        raise ValidationError("Peta harus berupa gambar JPG.")


def _titik(baris):
    bagian = [b for b in baris.replace(";", ",").replace("\t", ",").replace(" ", ",").split(",") if b]
    if len(bagian) != 2:
        return None
    try:
        float(bagian[0]), float(bagian[1])
    except ValueError:
        return None
    return bagian[0], bagian[1]


def validasi_koordinat(teks):
    for nomor, baris in enumerate(teks.splitlines(), 1):
        if baris.strip() and _titik(baris) is None:
            raise ValidationError(
                f"Baris {nomor} bukan koordinat X, Y (mis. 116.4286555860, -8.5628910461)."
            )


class DataTeknis(models.Model):
    """Isian terstruktur dari kajian teknis untuk dokumen izin (format PKKPR).

    Berbeda dengan PenilaianTeknis (catatan tetap), data ini boleh diperbarui pada tahap berikutnya:
    Dinas PUPR mengisi data tata ruang, Kantah ATR/BPN data PTP, Kepala Dinas data FPR dan keputusan.
    """

    permohonan = models.OneToOneField(
        Permohonan, verbose_name="permohonan", on_delete=models.CASCADE, related_name="data_teknis"
    )
    # Dinas PUPR: kesesuaian tata ruang.
    peruntukan_ruang = models.CharField(
        "jenis peruntukan pemanfaatan ruang", max_length=150, blank=True,
        help_text="Mis. Kawasan Pertanian (P).",
    )
    kdb_maks = models.CharField("koefisien dasar bangunan maksimum (KDB)", max_length=20, blank=True)
    klb_maks = models.CharField("koefisien lantai bangunan maksimum (KLB)", max_length=20, blank=True)
    kdh_min = models.CharField("koefisien dasar hijau minimum (KDH)", max_length=20, blank=True)
    gsb_min = models.CharField("garis sempadan bangunan minimum", max_length=40, blank=True)
    jarak_bebas_min = models.CharField("jarak bebas bangunan minimum", max_length=40, blank=True)
    ktb_min = models.CharField("koefisien tapak basement minimum", max_length=20, blank=True)
    jaringan_utilitas = models.CharField("jaringan utilitas kota", max_length=150, blank=True)
    indikasi_program = models.CharField("indikasi program pemanfaatan ruang", max_length=200, blank=True)
    persyaratan_pelaksanaan = models.TextField(
        "persyaratan pelaksanaan kegiatan pemanfaatan ruang", blank=True, help_text="Satu butir per baris."
    )
    peraturan_zonasi = models.TextField("uraian peraturan zonasi", blank=True)
    peta_delineasi = models.FileField(
        "peta delineasi (JPG)", upload_to=lokasi_peta, blank=True, validators=[validasi_peta]
    )
    # Kantah ATR/BPN: Pertimbangan Teknis Pertanahan.
    nomor_ptp = models.CharField("nomor PTP", max_length=80, blank=True)
    tanggal_ptp = models.DateField("tanggal PTP", null=True, blank=True)
    luas_disetujui = models.DecimalField(
        "luas tanah yang disetujui (m²)", max_digits=14, decimal_places=2, null=True, blank=True
    )
    koordinat_disetujui = models.TextField(
        "koordinat geografis yang disetujui",
        blank=True,
        help_text="Satu titik per baris: X (bujur), Y (lintang), mis. 116.4286555860, -8.5628910461.",
        validators=[validasi_koordinat],
    )
    # Kepala Dinas: keputusan akhir dan Forum Penataan Ruang.
    keputusan = models.CharField(
        "keputusan", max_length=12, choices=Keputusan, default=Keputusan.SELURUHNYA
    )
    nomor_fpr = models.CharField("nomor pertimbangan Forum Penataan Ruang", max_length=80, blank=True)
    tanggal_fpr = models.DateField("tanggal pertimbangan FPR", null=True, blank=True)
    perihal_fpr = models.CharField("perihal FPR", max_length=200, blank=True)
    diperbarui_pada = models.DateTimeField("diperbarui pada", auto_now=True)

    class Meta:
        verbose_name = "data teknis izin"
        verbose_name_plural = "data teknis izin"

    def __str__(self):
        return f"Data teknis {self.permohonan}"

    def titik_koordinat(self):
        """[(x, y), ...] dari isian koordinat; baris yang tidak terbaca dilewati."""
        return [t for t in map(_titik, self.koordinat_disetujui.splitlines()) if t]


class JenisSurat(models.TextChoices):
    PERMOHONAN_PUPR = "permohonan_pupr", "Surat permohonan pemanfaatan ruang (DPMPTSP ke Dinas PUPR)"
    PERMOHONAN_PTP = "permohonan_ptp", "Surat permohonan PTP (Dinas PUPR ke Kantah ATR/BPN)"
    BALASAN_PTP = "balasan_ptp", "Balasan PTP (Kantah ATR/BPN ke Dinas PUPR)"
    BALASAN_PUPR = "balasan_pupr", "Balasan Dinas PUPR ke DPMPTSP"


class SifatSurat(models.TextChoices):
    PERMOHONAN = "permohonan", "Permohonan"
    PERSETUJUAN = "persetujuan", "Persetujuan"
    PENOLAKAN = "penolakan", "Penolakan"


def lokasi_surat(surat, nama_berkas):
    return f"surat/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


class Surat(models.Model):
    """Surat antar-instansi dalam satu permohonan, dengan tanda dibaca penerima.

    Mode semi otomatis: berkas adalah surat bertanda tangan yang diunggah pengirim. Mode otomatis
    (nanti): berkas dibuat sistem dari format surat dan ditandatangani elektronik (dibuat_sistem).
    Instansi kosong = DPMPTSP. Isi surat tidak diubah setelah dikirim; hanya tanda dibaca diisi.
    """

    permohonan = models.ForeignKey(
        Permohonan, verbose_name="permohonan", on_delete=models.PROTECT, related_name="surat"
    )
    jenis = models.CharField("jenis surat", max_length=20, choices=JenisSurat)
    sifat = models.CharField("sifat", max_length=12, choices=SifatSurat, default=SifatSurat.PERMOHONAN)
    dari_instansi = models.ForeignKey(
        Instansi, verbose_name="dari", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    ke_instansi = models.ForeignKey(
        Instansi, verbose_name="kepada", null=True, blank=True, on_delete=models.PROTECT,
        related_name="surat_masuk",
    )
    nomor = models.CharField("nomor surat", max_length=120)
    tanggal = models.DateField("tanggal surat")
    perihal = models.CharField("perihal", max_length=200)
    berkas = models.FileField("berkas surat", upload_to=lokasi_surat, validators=[validasi_berkas])
    dibuat_sistem = models.BooleanField("dibuat dan ditandatangani sistem", default=False)
    dikirim_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="dikirim oleh", on_delete=models.PROTECT, related_name="+"
    )
    dikirim_pada = models.DateTimeField("dikirim pada", auto_now_add=True)
    dibaca_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="dibaca oleh", null=True, blank=True,
        on_delete=models.PROTECT, related_name="+",
    )
    dibaca_pada = models.DateTimeField("dibaca pada", null=True, blank=True)

    class Meta:
        verbose_name = "surat"
        verbose_name_plural = "surat"
        ordering = ["dikirim_pada", "id"]

    def __str__(self):
        return f"{self.nomor} ({self.get_jenis_display()})"

    @property
    def nama_pengirim(self):
        return self.dari_instansi.nama if self.dari_instansi else "DPMPTSP"

    @property
    def nama_penerima(self):
        return self.ke_instansi.nama if self.ke_instansi else "DPMPTSP"


class CekDokumenInstansi(models.Model):
    """Pemeriksaan ulang dokumen pemohon oleh Dinas PUPR dan Kantah ATR/BPN (per instansi).

    Dihapus saat pemohon mengganti berkasnya, sehingga berkas baru diperiksa ulang.
    """

    dokumen = models.ForeignKey(
        "Dokumen", verbose_name="dokumen", on_delete=models.CASCADE, related_name="cek_instansi"
    )
    instansi = models.ForeignKey(Instansi, verbose_name="instansi", on_delete=models.PROTECT, related_name="+")
    status = models.CharField("hasil cek", max_length=16, choices=StatusCek)
    catatan = models.CharField("catatan", max_length=255, blank=True)
    diperiksa_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="diperiksa oleh", on_delete=models.PROTECT, related_name="+"
    )
    waktu = models.DateTimeField("waktu", auto_now=True)

    class Meta:
        verbose_name = "cek dokumen instansi"
        verbose_name_plural = "cek dokumen instansi"
        constraints = [
            models.UniqueConstraint(fields=["dokumen", "instansi"], name="cek_dokumen_per_instansi")
        ]

    def __str__(self):
        return f"{self.dokumen} — {self.instansi}: {self.get_status_display()}"


def lokasi_izin(izin, nama_berkas):
    return f"izin/{uuid.uuid4().hex}{Path(nama_berkas).suffix.lower()}"


def kode_verifikasi_baru():
    return secrets.token_urlsafe(18)


class IzinTerbit(models.Model):
    permohonan = models.OneToOneField(
        Permohonan, verbose_name="permohonan", on_delete=models.PROTECT, related_name="izin_terbit"
    )
    nomor_izin = models.CharField("nomor izin", max_length=80, unique=True)
    tanggal_terbit = models.DateField("tanggal terbit")
    # IZ-09: dokumen dibuat sistem (dengan QR); petugas boleh mengganti dengan pindaian bertanda tangan.
    berkas = models.FileField("dokumen izin", upload_to=lokasi_izin, validators=[validasi_berkas])
    berkas_ttd = models.FileField(
        "dokumen bertanda tangan",
        upload_to=lokasi_izin,
        blank=True,
        validators=[validasi_berkas],
    )
    kode_verifikasi = models.CharField(
        "kode verifikasi", max_length=40, unique=True, default=kode_verifikasi_baru, editable=False
    )
    ditandatangani_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="divalidasi dan ditandatangani oleh",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        verbose_name = "izin terbit"
        verbose_name_plural = "izin terbit"

    def __str__(self):
        return self.nomor_izin

    @property
    def berkas_unduhan(self):
        return self.berkas_ttd or self.berkas


class PenomoranIzin(models.Model):
    """Nomor urut izin per jenis per tahun (IZ-06). Dikunci saat dipakai agar tidak ganda."""

    jenis_izin = models.ForeignKey(JenisIzin, on_delete=models.PROTECT, related_name="+")
    tahun = models.PositiveSmallIntegerField()
    terakhir = models.PositiveIntegerField(
        default=0,
        help_text="Nomor urut terakhir yang sudah dipakai. Izin berikutnya memakai angka ini + 1; "
        "isi dengan nomor terakhir dari buku agenda manual agar urutannya bersambung.",
    )

    class Meta:
        verbose_name = "penomoran izin"
        verbose_name_plural = "penomoran izin"
        constraints = [
            models.UniqueConstraint(fields=["jenis_izin", "tahun"], name="nomor_unik_per_tahun")
        ]

    def __str__(self):
        return f"{self.jenis_izin} {self.tahun}: {self.terakhir}"


class KodeEmail(models.TextChoices):
    DITERIMA = "diterima", "Permohonan diterima"
    PERLU_PERBAIKAN = "perlu_perbaikan", "Perlu perbaikan"
    PENILAIAN_TEKNIS = "penilaian_teknis", "Diteruskan ke Dinas PUPR"
    PERTANAHAN = "pertanahan", "Diteruskan ke Kantah ATR/BPN"
    DISETUJUI = "disetujui", "Menunggu validasi Kepala Dinas"
    DITOLAK = "ditolak", "Permohonan ditolak"
    TERBIT = "terbit", "Izin terbit"


class TemplateEmail(models.Model):
    kode = models.CharField("peristiwa", max_length=20, choices=KodeEmail, unique=True)
    subjek = models.CharField("subjek", max_length=200)
    isi = models.TextField(
        "isi",
        help_text="Penanda yang tersedia: {nama}, {nomor}, {jenis_izin}, {catatan}, {tautan}",
    )

    class Meta:
        verbose_name = "template email"
        verbose_name_plural = "template email"

    def __str__(self):
        return self.get_kode_display()
