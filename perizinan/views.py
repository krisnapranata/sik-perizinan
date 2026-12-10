from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from akun.models import Pemohon, Peran
from akun.permissions import bisa_kelola_pemohon, bisa_unduh_bukti_nib
from core.berkas import kirim_berkas, nama_aman
from perizinan import dasbor as dasbor_data
from perizinan import permissions as izin
from perizinan import services
from perizinan.forms import (
    TAHAP_AKHIR,
    CekStatusForm,
    FormulirForm,
    GantiDokumenIzinForm,
    PenilaianForm,
    SuratForm,
    SuratPuprForm,
    PermohonanBaruForm,
    TerbitForm,
    TeruskanForm,
    UnggahDokumenForm,
    form_data_teknis,
    isian_data,
    periksa_wajib,
)
from perizinan.models import (
    Aksi,
    CekDokumenInstansi,
    HasilPenilaian,
    JenisSurat,
    Surat,
    IzinTerbit,
    JenisIzin,
    PenilaianTeknis,
    Permohonan,
    StatusCek,
    StatusPermohonan,
)

S = StatusPermohonan

HASIL_AKSI = {
    Aksi.KIRIM: ("sah", "Diajukan"),
    Aksi.TERUSKAN: ("sah", "Lengkap, surat permohonan dikirim ke Dinas PUPR"),
    Aksi.SETUJUI: ("sah", "Lengkap"),
    Aksi.MINTA_PERBAIKAN: ("coret", "Dikembalikan untuk perbaikan"),
    Aksi.TOLAK: ("coret", "Ditolak"),
    Aksi.SESUAI_TATA_RUANG: ("sah", "Sesuai tata ruang, surat permohonan PTP dikirim"),
    Aksi.REVISI_LOKASI: ("coret", "Dikembalikan untuk perbaikan / revisi lokasi"),
    Aksi.TOLAK_TATA_RUANG: ("coret", "Tidak sesuai tata ruang, balasan penolakan ke DPMPTSP"),
    Aksi.HASIL_PTP: ("sah", "Surat balasan PTP dikirim ke Dinas PUPR"),
    Aksi.KEMBALIKAN_INSTANSI: ("coret", "Dokumen perlu perbaikan, dikembalikan ke pemohon"),
    Aksi.BALASAN_PUPR: ("sah", "Surat balasan dikirim ke DPMPTSP"),
    Aksi.MEMENUHI: ("sah", "Memenuhi"),
    Aksi.TIDAK_MEMENUHI: ("coret", "Tidak memenuhi"),
    Aksi.TERBIT: ("sah", "Divalidasi dan ditandatangani (TTE)"),
}


def tahapan(permohonan, riwayat):
    """Langkah alur proses perizinan (alur-proses-perizinan.md) untuk putaran pengajuan terakhir."""
    kiriman = [i for i, r in enumerate(riwayat) if r.aksi == Aksi.KIRIM]
    putaran = riwayat[kiriman[-1]:] if kiriman else []

    def keputusan(dari, *aksi):
        cocok = [r for r in putaran if r.dari_status == dari and r.aksi in aksi]
        return cocok[-1] if cocok else None

    def langkah(nama, entri, aktif, menunggu="Sedang diproses"):
        if entri is not None:
            kondisi, hasil = HASIL_AKSI[entri.aksi]
            return {"tahap": nama, "kondisi": kondisi, "hasil": hasil,
                    "petugas": entri.verifikator.nama, "waktu": entri.waktu}
        return {"tahap": nama, "kondisi": "aktif" if aktif else "", "petugas": "", "waktu": None,
                "hasil": menunggu if aktif else ""}

    if not putaran:
        return []
    di_instansi = f"Di {permohonan.instansi_penilai}" if permohonan.instansi_penilai else ""
    baris = [
        langkah("Pengajuan pemohon", putaran[0], False),
        langkah(
            "Verifikasi administrasi DPMPTSP",
            keputusan(S.DIAJUKAN, Aksi.TERUSKAN, Aksi.SETUJUI, Aksi.MINTA_PERBAIKAN, Aksi.TOLAK),
            permohonan.status == S.DIAJUKAN,
        ),
    ]
    if permohonan.jenis_izin.perlu_kajian_teknis or keputusan(S.DIAJUKAN, Aksi.TERUSKAN):
        baris += [
            langkah(
                "Verifikasi tata ruang Dinas PUPR",
                keputusan(S.PENILAIAN_TEKNIS, Aksi.SESUAI_TATA_RUANG, Aksi.REVISI_LOKASI,
                          Aksi.TOLAK_TATA_RUANG, Aksi.MEMENUHI, Aksi.TIDAK_MEMENUHI),
                permohonan.status == S.PENILAIAN_TEKNIS,
                menunggu=di_instansi,
            ),
            langkah(
                "Pertimbangan teknis pertanahan ATR/BPN",
                keputusan(S.KAJIAN_PERTANAHAN, Aksi.HASIL_PTP, Aksi.KEMBALIKAN_INSTANSI),
                permohonan.status == S.KAJIAN_PERTANAHAN,
                menunggu=di_instansi,
            ),
            langkah(
                "Balasan Dinas PUPR ke DPMPTSP",
                keputusan(S.TANGGAPAN_PUPR, Aksi.BALASAN_PUPR)
                or keputusan(S.PENILAIAN_TEKNIS, Aksi.TOLAK_TATA_RUANG),
                permohonan.status == S.TANGGAPAN_PUPR,
                menunggu=di_instansi,
            ),
        ]
    baris.append(
        langkah("Validasi akhir dan TTE Kepala Dinas", keputusan(S.DISETUJUI, Aksi.TERBIT, Aksi.TOLAK),
                permohonan.status == S.DISETUJUI, menunggu="Menunggu validasi dan tanda tangan")
    )
    terbit = permohonan.status == S.TERBIT
    baris.append({"tahap": "Unduh Surat Izin Non-Berusaha", "kondisi": "sah" if terbit else "",
                  "hasil": "Siap diunduh pemohon" if terbit else "", "petugas": "", "waktu": None})
    return baris


def _ambil(request, nomor):
    """404, bukan 403: keberadaan nomor tidak dibocorkan ke pengguna yang tidak berhak."""
    return get_object_or_404(
        izin.permohonan_terlihat(request.user).select_related(
            "pemohon__user", "izin_terbit", "instansi_penilai"
        ),
        nomor_registrasi=nomor,
    )


def beranda(request):
    pengguna = request.user
    if pengguna.is_authenticated:
        if pengguna.pemeriksa or pengguna.peran == Peran.PEMOHON:
            return redirect("perizinan:dasbor")
        if izin.bisa_lihat_laporan(pengguna):
            return redirect("basisdata:statistik")
    from basisdata.kueri import rekap_oss
    from basisdata.models import ProyekOSS

    return render(
        request,
        "beranda.html",
        {"form": CekStatusForm(), "ringkasan": rekap_oss(ProyekOSS.objects.all())},
    )


@login_required
def dasbor(request):
    pengguna = request.user
    if not (pengguna.pemeriksa or pengguna.peran == Peran.PEMOHON):
        raise PermissionDenied
    return render(request, "perizinan/dasbor.html", {"d": dasbor_data.ringkasan(pengguna)})


def katalog(request):
    """IZ-02: jenis izin, persyaratan, dan alurnya; bisa dibaca sebelum mendaftar."""
    jenis = JenisIzin.objects.filter(aktif=True).prefetch_related("syarat")
    return render(request, "perizinan/katalog.html", {"daftar_jenis": jenis})


def katalog_detail(request, pk):
    jenis = get_object_or_404(JenisIzin.objects.select_related("instansi", "instansi_pertanahan"), pk=pk, aktif=True)
    return render(
        request,
        "perizinan/katalog_detail.html",
        {"j": jenis, "syarat": jenis.syarat.filter(aktif=True)},
    )


def cek_status(request):
    """Hanya status, jenis izin, tahapan, dan tanggal. Tanpa data pribadi."""
    form = CekStatusForm(request.GET or None)
    hasil, dicari, langkah = None, False, []
    if form.is_valid():
        dicari = True
        nomor = form.cleaned_data["nomor"].strip().upper()
        hasil = (
            Permohonan.objects.filter(nomor_registrasi=nomor)
            .exclude(status=S.DRAF)
            .select_related("jenis_izin", "instansi_penilai")
            .first()
        )
        if hasil:
            langkah = tahapan(hasil, list(hasil.riwayat.select_related("verifikator")))
            for b in langkah:
                b["petugas"] = ""  # nama petugas tidak dibuka ke publik
    return render(
        request,
        "perizinan/cek_status.html",
        {"form": form, "hasil": hasil, "dicari": dicari, "tahapan": langkah},
    )


def verifikasi_izin(request, kode):
    """IZ-09: tujuan kode QR di dokumen izin. Nama pemohon disamarkan (UU PDP)."""
    izin_terbit = (
        IzinTerbit.objects.select_related("permohonan__jenis_izin", "permohonan__pemohon",
                                          "permohonan__kecamatan")
        .filter(kode_verifikasi=kode)
        .first()
    )
    nama = ""
    if izin_terbit:
        nama = " ".join(
            k[0] + "*" * (len(k) - 2) + k[-1] if len(k) > 2 else k
            for k in izin_terbit.permohonan.pemohon.nama.split()
        )
    from akun import demo

    return render(request, "perizinan/verifikasi_izin.html", {
        "izin": izin_terbit, "nama_samar": nama,
        # Data demo boleh ada di production: dokumennya tidak boleh terbaca sebagai izin asli.
        "contoh": bool(izin_terbit and demo.adalah_permohonan_demo(izin_terbit.permohonan)),
    })


@login_required
def daftar(request):
    permohonan = izin.permohonan_terlihat(request.user)
    halaman = Paginator(permohonan, 25).get_page(request.GET.get("halaman"))
    return render(request, "perizinan/daftar.html", {"halaman": halaman})


def _pemohon_dari(request, pemohon_id):
    """None berarti akun pemohon belum melengkapi data dirinya."""
    if pemohon_id is None:
        pemohon = Pemohon.objects.filter(user=request.user).first()
        if pemohon is None and request.user.peran != Peran.PEMOHON:
            raise PermissionDenied
        return pemohon
    pemohon = get_object_or_404(Pemohon, pk=pemohon_id)
    if not bisa_kelola_pemohon(request.user, pemohon):
        raise PermissionDenied
    return pemohon


@login_required
def baru(request, pemohon_id=None):
    pemohon = _pemohon_dari(request, pemohon_id)
    if pemohon is None:
        messages.info(request, "Lengkapi data diri Anda sebelum mengajukan izin.")
        return redirect("akun:profil")
    awal = {"jenis_izin": request.GET.get("jenis")} if request.GET.get("jenis") else None
    form = PermohonanBaruForm(request.POST or None, initial=awal)
    if request.method == "POST" and form.is_valid():
        try:
            permohonan = services.buat_permohonan(
                pemohon, form.cleaned_data["jenis_izin"], request.user
            )
        except services.TransisiTidakValid as galat:
            messages.error(request, str(galat))
        else:
            messages.info(request, "Isi formulir lokasi, unggah syarat, lalu kirim permohonan.")
            return redirect("perizinan:detail", permohonan.nomor_registrasi)
    return render(request, "perizinan/baru.html", {"form": form, "pemohon": pemohon})


@login_required
def detail(request, nomor):
    permohonan = _ambil(request, nomor)
    pengguna = request.user
    if pengguna.pemeriksa:
        services.tandai_dibaca(permohonan, pengguna)  # penerima surat membuka permohonan = sudah dibaca
    dokumen = {d.syarat_id: d for d in permohonan.dokumen.select_related("syarat")}
    cek_instansi = {}
    for c in CekDokumenInstansi.objects.filter(dokumen__permohonan=permohonan).select_related("instansi"):
        cek_instansi.setdefault(c.dokumen_id, []).append(c)
    baris_syarat = [
        (s, dokumen.get(s.pk), cek_instansi.get(dokumen[s.pk].pk, []) if s.pk in dokumen else [])
        for s in permohonan.syarat_berlaku()
    ]
    bisa_perbaiki = izin.bisa_perbaiki(pengguna, permohonan)
    bisa_verifikasi = izin.bisa_verifikasi(pengguna, permohonan)
    bisa_validasi = izin.bisa_validasi(pengguna, permohonan)
    tahap_nilai = services.tahap_penilaian(permohonan)
    riwayat = list(permohonan.riwayat.select_related("verifikator"))
    konteks = {
        "p": permohonan,
        "baris_syarat": baris_syarat,
        "riwayat": riwayat,
        "tahapan": tahapan(permohonan, riwayat),
        "penilaian": list(permohonan.penilaian.select_related("instansi", "penilai")),
        "bisa_perbaiki": bisa_perbaiki,
        "bisa_cek": izin.bisa_cek_dokumen(pengguna, permohonan),
        "bisa_nilai": izin.bisa_nilai(pengguna, permohonan),
        "bisa_ganti_izin": izin.bisa_ganti_dokumen_izin(pengguna, permohonan),
        "kekurangan": services.kekurangan(permohonan) if bisa_perbaiki else [],
        "aksi": [a for a in services.aksi_tersedia(permohonan) if a != Aksi.TERUSKAN]
        if bisa_verifikasi else [],
        "form_surat_pupr": SuratPuprForm(permohonan=permohonan)
        if bisa_verifikasi and Aksi.TERUSKAN in services.aksi_tersedia(permohonan) else None,
        "bisa_cek_instansi": izin.bisa_cek_dokumen_instansi(pengguna, permohonan),
        "surat": list(permohonan.surat.select_related("dari_instansi", "ke_instansi", "dibaca_oleh"))
        if izin.bisa_lihat_surat(pengguna, permohonan) else [],
        "balasan_pupr": permohonan.surat.filter(jenis=JenisSurat.BALASAN_PUPR).last()
        if bisa_validasi else None,
        # Surat wajib tergantung hasil yang dipilih: dicek di server, bukan atribut required HTML.
        "form_surat": SuratForm(perihal=PERIHAL_TAHAP.get(tahap_nilai, ""), use_required_attribute=False)
        if tahap_nilai else None,
        "bisa_validasi": bisa_validasi,
        "tahap_nilai": tahap_nilai,
        "form_formulir": FormulirForm(instance=permohonan) if bisa_perbaiki else None,
        "form_teruskan": TeruskanForm(initial={"instansi": permohonan.jenis_izin.instansi_id}),
        "form_nilai": PenilaianForm(tahap=tahap_nilai, permohonan=permohonan) if tahap_nilai else None,
        "form_data": form_data_teknis(tahap_nilai, permohonan) if tahap_nilai else None,
        "form_data_akhir": form_data_teknis(TAHAP_AKHIR, permohonan) if bisa_validasi else None,
        "data_teknis": getattr(permohonan, "data_teknis", None),
        "form_terbit": TerbitForm(),
        "form_ganti_izin": GantiDokumenIzinForm(),
        "izin_terbit": getattr(permohonan, "izin_terbit", None),
        "Aksi": Aksi,
        "StatusCek": StatusCek,
    }
    return render(request, "perizinan/detail.html", konteks)


PERIHAL_TAHAP = {
    "tata_ruang": "Permohonan Pertimbangan Teknis Pertanahan",
    "pertanahan": "Pertimbangan Teknis Pertanahan",
    "balasan": "Pertimbangan Pemanfaatan Ruang",
}


def _data_sah(form, form_data, tahap, positif):
    """Form utama sah, dan data teknis (bila ada) sah; isian wajib hanya bila hasilnya positif."""
    if not form.is_valid():
        return False
    if form_data is None:
        return True
    if not form_data.is_valid():
        return False
    return periksa_wajib(form_data, tahap) if positif(form) else True


def _kembali(permohonan):
    return redirect("perizinan:detail", permohonan.nomor_registrasi)


def _pesan_form(request, form):
    for galat in form.errors.values():
        messages.error(request, " ".join(galat))


def _pesan_surat(request, form):
    for nama, galat in form.errors.items():
        label = form.fields[nama].label if nama in form.fields else "Surat"
        messages.error(request, f"{label}: {' '.join(galat)}")


@login_required
@require_POST
def formulir(request, nomor):
    permohonan = _ambil(request, nomor)
    form = FormulirForm(request.POST, instance=permohonan)
    if form.is_valid():
        try:
            services.simpan_formulir(permohonan, form, request.user)
            messages.success(request, "Formulir disimpan.")
        except services.TransisiTidakValid as galat:
            messages.error(request, str(galat))
    else:
        _pesan_form(request, form)
    return _kembali(permohonan)


@login_required
@require_POST
def unggah(request, nomor, syarat_id):
    permohonan = _ambil(request, nomor)
    syarat = get_object_or_404(permohonan.syarat_berlaku(), pk=syarat_id)
    form = UnggahDokumenForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            services.unggah_dokumen(permohonan, syarat, form.cleaned_data["berkas"], request.user)
            messages.success(request, f"{syarat.nama} berhasil diunggah.")
        except services.TransisiTidakValid as galat:
            messages.error(request, str(galat))
    else:
        _pesan_form(request, form)
    return _kembali(permohonan)


@login_required
@require_POST
def kirim(request, nomor):
    permohonan = _ambil(request, nomor)
    try:
        services.kirim(permohonan, request.user)
        messages.success(request, "Permohonan terkirim dan masuk antrean verifikasi.")
    except services.TransisiTidakValid as galat:
        messages.error(request, str(galat))
    return _kembali(permohonan)


@login_required
def antrean(request):
    if not request.user.pemeriksa:
        raise PermissionDenied
    halaman = Paginator(services.antrean(request.user), 25).get_page(request.GET.get("halaman"))
    return render(request, "perizinan/antrean.html", {"halaman": halaman, "antrean": True})


@login_required
@require_POST
def aksi(request, nomor):
    permohonan = _ambil(request, nomor)
    form = TeruskanForm(request.POST)
    instansi = form.cleaned_data["instansi"] if form.is_valid() else None
    try:
        services.proses(
            permohonan,
            request.POST.get("aksi", ""),
            request.user,
            request.POST.get("catatan", ""),
            instansi=instansi,
        )
        messages.success(request, "Keputusan tersimpan.")
    except services.TransisiTidakValid as galat:
        messages.error(request, str(galat))
    return _kembali(permohonan)


@login_required
@require_POST
def cek(request, nomor, dokumen_id):
    permohonan = _ambil(request, nomor)
    dokumen = get_object_or_404(permohonan.dokumen, pk=dokumen_id)
    periksa = (services.cek_dokumen_instansi if izin.bisa_cek_dokumen_instansi(request.user, permohonan)
               else services.cek_dokumen)
    try:
        periksa(
            dokumen,
            request.POST.get("status_cek", ""),
            request.user,
            request.POST.get("catatan", ""),
        )
    except services.TransisiTidakValid as galat:
        messages.error(request, str(galat))
    return _kembali(permohonan)


@login_required
@require_POST
def nilai(request, nomor):
    permohonan = _ambil(request, nomor)
    tahap = services.tahap_penilaian(permohonan)
    if tahap is None:
        messages.error(request, "Permohonan tidak sedang dalam kajian teknis.")
        return _kembali(permohonan)
    form = PenilaianForm(request.POST, request.FILES, tahap=tahap, permohonan=permohonan)
    form_data = form_data_teknis(tahap, permohonan, request.POST, request.FILES)
    if not _data_sah(form, form_data, tahap, lambda f: f.cleaned_data["hasil"] == HasilPenilaian.MEMENUHI):
        _pesan_form(request, form_data if form.is_valid() else form)
        return _kembali(permohonan)
    surat = None
    if services.jenis_surat_keluar(tahap, form.cleaned_data["hasil"]):
        form_surat = SuratForm(request.POST, request.FILES)
        if not form_surat.is_valid():
            _pesan_surat(request, form_surat)
            return _kembali(permohonan)
        surat = form_surat.isian()
    if form.is_valid():
        try:
            services.nilai(
                permohonan,
                request.user,
                form.cleaned_data["hasil"],
                form.cleaned_data["rekomendasi"],
                form.cleaned_data["berkas"],
                instansi_lanjut=form.cleaned_data.get("instansi_lanjut"),
                data_teknis=isian_data(form_data) if form_data else None,
                surat=surat,
            )
            messages.success(request, "Hasil penilaian tersimpan.")
        except services.TransisiTidakValid as galat:
            messages.error(request, str(galat))
    else:
        _pesan_form(request, form)
    return _kembali(permohonan)


@login_required
@require_POST
def terbit(request, nomor):
    permohonan = _ambil(request, nomor)
    form = TerbitForm(request.POST, request.FILES)
    form_data = form_data_teknis(TAHAP_AKHIR, permohonan, request.POST, request.FILES)
    if not _data_sah(form, form_data, TAHAP_AKHIR, lambda f: True):
        _pesan_form(request, form_data if form.is_valid() else form)
        return _kembali(permohonan)
    if form.is_valid():
        try:
            services.terbitkan(
                permohonan, request.user, form.cleaned_data["berkas_ttd"],
                data_akhir=isian_data(form_data) if form_data else None,
            )
            messages.success(request, "Izin divalidasi, ditandatangani, dan terbit. Nomor izin dibuat otomatis.")
        except services.TransisiTidakValid as galat:
            messages.error(request, str(galat))
    else:
        _pesan_form(request, form)
    return _kembali(permohonan)


@login_required
@require_POST
def ganti_dokumen_izin(request, nomor):
    permohonan = _ambil(request, nomor)
    if not izin.bisa_ganti_dokumen_izin(request.user, permohonan):
        raise PermissionDenied
    form = GantiDokumenIzinForm(request.POST, request.FILES)
    if form.is_valid():
        services.ganti_dokumen_izin(permohonan, form.cleaned_data["berkas"], request.user)
        messages.success(request, "Dokumen bertanda tangan disimpan.")
    else:
        _pesan_form(request, form)
    return _kembali(permohonan)


def _tampil(request):
    """?lihat=1 menampilkan berkas di browser (pratinjau); tanpa itu berkas diunduh."""
    return request.GET.get("lihat") == "1"


@login_required
def unduh_dokumen(request, nomor, dokumen_id):
    permohonan = _ambil(request, nomor)
    dokumen = get_object_or_404(permohonan.dokumen.select_related("syarat"), pk=dokumen_id)
    nama = nama_aman(f"{permohonan.nomor_registrasi}-{dokumen.syarat.nama}", dokumen.berkas)
    return kirim_berkas(request.user, dokumen.berkas, nama, dokumen, tampil=_tampil(request))


@login_required
def unduh_izin(request, nomor):
    permohonan = _ambil(request, nomor)
    izin_terbit = get_object_or_404(IzinTerbit, permohonan=permohonan)
    berkas = izin_terbit.berkas_unduhan
    nama = nama_aman(f"izin-{permohonan.nomor_registrasi}", berkas)
    return kirim_berkas(request.user, berkas, nama, izin_terbit, tampil=_tampil(request))


@login_required
def unduh_rekomendasi(request, nomor, penilaian_id):
    permohonan = _ambil(request, nomor)
    penilaian = get_object_or_404(PenilaianTeknis, pk=penilaian_id, permohonan=permohonan)
    nama = nama_aman(f"rekomendasi-{permohonan.nomor_registrasi}", penilaian.berkas)
    return kirim_berkas(request.user, penilaian.berkas, nama, penilaian, tampil=_tampil(request))


@login_required
@require_POST
def kirim_surat_pupr(request, nomor):
    """Langkah 5: berkas lengkap, surat permohonan bertanda tangan dikirim ke Dinas PUPR."""
    permohonan = _ambil(request, nomor)
    form = SuratPuprForm(request.POST, request.FILES, permohonan=permohonan)
    if not form.is_valid():
        _pesan_surat(request, form)
        return _kembali(permohonan)
    try:
        services.proses(permohonan, Aksi.TERUSKAN, request.user, request.POST.get("catatan", ""),
                        instansi=form.cleaned_data["instansi"], surat=form.isian())
        messages.success(request, "Surat permohonan terkirim ke Dinas PUPR.")
    except services.TransisiTidakValid as galat:
        messages.error(request, str(galat))
    return _kembali(permohonan)


@login_required
def draf_surat_pupr(request, nomor):
    """Draf surat DPMPTSP ke Dinas PUPR sesuai format, untuk ditandatangani lalu diunggah kembali."""
    from datetime import date

    from akun.models import Instansi
    from perizinan.surat import draf_permohonan_pupr

    permohonan = _ambil(request, nomor)
    if not izin.bisa_verifikasi(request.user, permohonan):
        raise Http404
    instansi = Instansi.objects.filter(pk=request.GET.get("surat-instansi") or 0).first() \
        or permohonan.jenis_izin.instansi
    try:
        tanggal = date.fromisoformat(request.GET.get("surat-tanggal", ""))
    except ValueError:
        tanggal = timezone.localdate()
    nomor_surat = request.GET.get("surat-nomor", "").strip() or "500.16.7.4/      /PM/    /    "
    perihal = request.GET.get("surat-perihal", "").strip() or "Permohonan Pemanfaatan Ruang"
    respons = HttpResponse(draf_permohonan_pupr(permohonan, instansi, nomor_surat, tanggal, perihal),
                           content_type="application/pdf")
    respons["Content-Disposition"] = f'inline; filename="draf-surat-pupr-{permohonan.nomor_registrasi}.pdf"'
    return respons


@login_required
def unduh_surat(request, nomor, surat_id):
    permohonan = _ambil(request, nomor)
    if not izin.bisa_lihat_surat(request.user, permohonan):
        raise Http404
    surat = get_object_or_404(Surat, pk=surat_id, permohonan=permohonan)
    nama = nama_aman(f"surat-{surat.get_jenis_display()[:40]}-{permohonan.nomor_registrasi}", surat.berkas)
    return kirim_berkas(request.user, surat.berkas, nama, surat, tampil=_tampil(request))


@login_required
def unduh_peta(request, nomor):
    permohonan = _ambil(request, nomor)
    data = getattr(permohonan, "data_teknis", None)
    if data is None or not data.peta_delineasi:
        raise Http404
    nama = nama_aman(f"peta-{permohonan.nomor_registrasi}", data.peta_delineasi)
    return kirim_berkas(request.user, data.peta_delineasi, nama, data, tampil=_tampil(request))


@login_required
def pratinjau_izin(request, nomor):
    """Draf dokumen izin dari data saat ini, untuk diperiksa petugas/instansi/Kepala Dinas sebelum TTE.

    Tidak disimpan dan tidak memakai nomor resmi; tanda tangan belum tercetak.
    """
    from perizinan.dokumen_izin import buat_pdf

    permohonan = _ambil(request, nomor)
    if not request.user.pemeriksa or hasattr(permohonan, "izin_terbit"):
        raise Http404
    draf = IzinTerbit(
        permohonan=permohonan, nomor_izin="(dibuat saat ditandatangani)",
        tanggal_terbit=timezone.localdate(),
    )
    respons = HttpResponse(buat_pdf(draf, draf=True), content_type="application/pdf")
    respons["Content-Disposition"] = f'inline; filename="draf-{permohonan.nomor_registrasi}.pdf"'
    return respons


@login_required
def unduh_nib(request, pemohon_id):
    pemohon = get_object_or_404(Pemohon, pk=pemohon_id)
    if not bisa_unduh_bukti_nib(request.user, pemohon):
        raise Http404
    return kirim_berkas(
        request.user,
        pemohon.bukti_nib,
        nama_aman("bukti-nib", pemohon.bukti_nib),
        pemohon,
        tampil=_tampil(request),
    )
