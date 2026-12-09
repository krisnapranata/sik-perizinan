from django import forms
from django.utils import timezone

from akun.models import Instansi
from core.validators import validasi_berkas
from perizinan.models import (
    DataTeknis,
    FormatDokumen,
    HasilPenilaian,
    JenisIzin,
    Permohonan,
    TahapPenilaian,
)


class PermohonanBaruForm(forms.Form):
    jenis_izin = forms.ModelChoiceField(JenisIzin.objects.filter(aktif=True), label="Jenis izin")


class FormulirForm(forms.ModelForm):
    """Data formulir permohonan: lokasi objek dan rencana kegiatan (PRD IZ-03)."""

    class Meta:
        model = Permohonan
        fields = [
            "lokasi_alamat",
            "kecamatan",
            "kelurahan_nama",
            "luas_tanah",
            "koordinat",
            "rencana_kegiatan",
            "bertindak_atas_nama",
            "ketinggian_min",
            "ketinggian_maks",
            "ada_rencana_teknis",
            "selaku",
            "nomor_surat_pemohon",
            "tanggal_surat_pemohon",
        ]
        widgets = {
            "tanggal_surat_pemohon": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "lokasi_alamat": forms.Textarea(attrs={"rows": 2}),
            "rencana_kegiatan": forms.Textarea(attrs={"rows": 3}),
            "luas_tanah": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nama in ("lokasi_alamat", "kecamatan", "rencana_kegiatan"):
            self.fields[nama].required = True
        # Isian tambahan hanya untuk izin berformat PKKPR.
        if self.instance.jenis_izin.format_dokumen != FormatDokumen.PKKPR:
            for nama in KOLOM_PKKPR_PEMOHON:
                del self.fields[nama]


KOLOM_PKKPR_PEMOHON = (
    "bertindak_atas_nama", "ketinggian_min", "ketinggian_maks", "ada_rencana_teknis", "selaku",
    "nomor_surat_pemohon", "tanggal_surat_pemohon",
)


class UnggahDokumenForm(forms.Form):
    berkas = forms.FileField(label="Berkas (PDF/JPG, maks. 5 MB)", validators=[validasi_berkas])


class TeruskanForm(forms.Form):
    instansi = forms.ModelChoiceField(
        Instansi.objects.filter(aktif=True), label="Instansi teknis tujuan", required=False
    )


class SuratForm(forms.Form):
    """Surat keluar bertanda tangan (mode semi otomatis): nomor, tanggal, perihal, dan berkasnya."""

    nomor = forms.CharField(label="Nomor surat", max_length=120)
    tanggal = forms.DateField(label="Tanggal surat", widget=forms.DateInput(attrs={"type": "date"}))
    perihal = forms.CharField(label="Perihal", max_length=200, required=False)
    berkas = forms.FileField(
        label="Surat bertanda tangan (PDF/JPG)", validators=[validasi_berkas],
        help_text="Pindaian surat yang sudah ditandatangani dan dicap, atau PDF dari aplikasi TTE.",
    )

    def __init__(self, *args, perihal="", **kwargs):
        kwargs.setdefault("prefix", "surat")
        super().__init__(*args, **kwargs)
        self.fields["perihal"].initial = perihal
        if not self.is_bound:
            self.fields["tanggal"].initial = timezone.localdate()

    def isian(self):
        return dict(self.cleaned_data)


class SuratPuprForm(SuratForm):
    """Langkah 5: surat permohonan pemanfaatan ruang DPMPTSP ke Dinas PUPR."""

    instansi = forms.ModelChoiceField(Instansi.objects.filter(aktif=True), label="Dinas tujuan")
    field_order = ["instansi", "nomor", "tanggal", "perihal", "berkas"]

    def __init__(self, *args, permohonan=None, **kwargs):
        super().__init__(*args, perihal="Permohonan Pemanfaatan Ruang", **kwargs)
        if permohonan is not None and not self.is_bound:
            self.fields["instansi"].initial = permohonan.jenis_izin.instansi_id
            hari = timezone.localdate()
            self.fields["nomor"].initial = f"500.16.7.4/    /PM/{hari.month:02d}/{hari.year}"


class CekInstansiForm(forms.Form):
    status_cek = forms.ChoiceField(choices=[("sesuai", "Sesuai"), ("tidak_sesuai", "Tidak sesuai")])
    catatan = forms.CharField(max_length=255, required=False)


H = HasilPenilaian
PILIHAN_HASIL = {
    TahapPenilaian.TATA_RUANG: [
        (H.MEMENUHI, "Sesuai tata ruang (RTRW): kirim surat permohonan PTP ke Kantah ATR/BPN"),
        (H.REVISI, "Perlu perbaikan dokumen / revisi rencana lokasi: kembalikan ke pemohon"),
        (H.TIDAK_MEMENUHI, "Tidak sesuai tata ruang: kirim surat balasan penolakan ke DPMPTSP"),
    ],
    TahapPenilaian.PERTANAHAN: [
        (H.MEMENUHI, "PTP: dapat dipertimbangkan, kirim surat balasan ke Dinas PUPR"),
        (H.TIDAK_MEMENUHI, "PTP: tidak dapat dipertimbangkan, kirim surat balasan ke Dinas PUPR"),
        (H.REVISI, "Dokumen perlu perbaikan: kembalikan ke pemohon"),
    ],
    TahapPenilaian.BALASAN: [
        (H.MEMENUHI, "Persetujuan: kirim surat balasan ke DPMPTSP"),
        (H.TIDAK_MEMENUHI, "Penolakan: kirim surat balasan ke DPMPTSP"),
    ],
}
LABEL_BERKAS = {
    TahapPenilaian.TATA_RUANG: "Berita acara / lampiran kajian (opsional, PDF/JPG)",
    TahapPenilaian.PERTANAHAN: "Lampiran kajian PTP (opsional, PDF/JPG)",
    TahapPenilaian.BALASAN: "Lampiran (opsional, PDF/JPG)",
}
LABEL_REKOMENDASI = {
    TahapPenilaian.TATA_RUANG: "Hasil kajian tata ruang / alasan",
    TahapPenilaian.PERTANAHAN: "Hasil Pertimbangan Teknis Pertanahan / alasan",
    TahapPenilaian.BALASAN: "Ringkasan isi balasan",
}


class PenilaianForm(forms.Form):
    """Kajian teknis Dinas PUPR (tata ruang) atau Kantah ATR/BPN (PTP)."""

    hasil = forms.ChoiceField(choices=HasilPenilaian.choices, label="Hasil penilaian",
                              widget=forms.RadioSelect)
    instansi_lanjut = forms.ModelChoiceField(
        Instansi.objects.filter(aktif=True),
        label="Kantah ATR/BPN tujuan PTP",
        required=False,
        help_text="Dipakai bila lokasi sesuai tata ruang.",
    )
    rekomendasi = forms.CharField(label="Rekomendasi / alasan", widget=forms.Textarea(attrs={"rows": 3}))
    berkas = forms.FileField(
        label="Berkas rekomendasi (opsional, PDF/JPG)", required=False, validators=[validasi_berkas]
    )

    def __init__(self, *args, tahap=TahapPenilaian.TATA_RUANG, permohonan=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hasil"].choices = PILIHAN_HASIL[tahap]
        self.fields["berkas"].label = LABEL_BERKAS[tahap]
        self.fields["rekomendasi"].label = LABEL_REKOMENDASI[tahap]
        if tahap == TahapPenilaian.TATA_RUANG:
            if permohonan is not None:
                self.fields["instansi_lanjut"].initial = permohonan.jenis_izin.instansi_pertanahan_id
                self.fields["instansi_lanjut"].queryset = Instansi.objects.filter(aktif=True).exclude(
                    pk=permohonan.instansi_penilai_id
                )
        else:
            del self.fields["instansi_lanjut"]


# Isian data teknis per tahap untuk dokumen izin format PKKPR (perizinan/dokumen_izin.py).
TAHAP_AKHIR = "akhir"
KOLOM_DATA = {
    TahapPenilaian.TATA_RUANG: [
        "peruntukan_ruang", "kdb_maks", "klb_maks", "kdh_min", "gsb_min", "jarak_bebas_min", "ktb_min",
        "jaringan_utilitas", "indikasi_program", "persyaratan_pelaksanaan", "peraturan_zonasi",
        "peta_delineasi",
    ],
    TahapPenilaian.PERTANAHAN: ["nomor_ptp", "tanggal_ptp", "luas_disetujui", "koordinat_disetujui"],
    TAHAP_AKHIR: ["keputusan", "nomor_fpr", "tanggal_fpr", "perihal_fpr"],
}
# Wajib bila hasilnya positif (lokasi sesuai / PTP dapat dipertimbangkan / izin ditandatangani).
WAJIB_DATA = {
    TahapPenilaian.TATA_RUANG: ["peruntukan_ruang"],
    TahapPenilaian.PERTANAHAN: ["nomor_ptp", "tanggal_ptp", "luas_disetujui"],
    TAHAP_AKHIR: ["keputusan"],
}
WIDGET_DATA = {
    "persyaratan_pelaksanaan": forms.Textarea(attrs={"rows": 3}),
    "peraturan_zonasi": forms.Textarea(attrs={"rows": 3}),
    "koordinat_disetujui": forms.Textarea(attrs={"rows": 4, "class": "kode"}),
    "tanggal_ptp": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "tanggal_fpr": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "luas_disetujui": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
}


def form_data_teknis(tahap, permohonan, data=None, files=None):
    """Form data teknis untuk tahap ini, atau None (jenis izin bukan PKKPR / tahap tanpa isian)."""
    if permohonan.jenis_izin.format_dokumen != FormatDokumen.PKKPR or tahap not in KOLOM_DATA:
        return None
    # permohonan_id (bukan permohonan=) agar objek yang belum disimpan tidak menempel di permohonan.
    contoh = DataTeknis.objects.filter(permohonan=permohonan).first() or DataTeknis(
        permohonan_id=permohonan.pk
    )
    if tahap == TahapPenilaian.PERTANAHAN and contoh.luas_disetujui is None:
        contoh.luas_disetujui = permohonan.luas_tanah
    kelas = forms.modelform_factory(DataTeknis, fields=KOLOM_DATA[tahap], widgets=WIDGET_DATA)
    return kelas(data, files, instance=contoh, prefix="dt")


def periksa_wajib(form, tahap):
    """Tandai isian wajib yang kosong. Dipanggil hanya bila hasilnya positif."""
    for nama in WAJIB_DATA[tahap]:
        if form.cleaned_data.get(nama) in (None, ""):
            label = form.fields[nama].label
            form.add_error(nama, f"{label[:1].upper()}{label[1:]} wajib diisi untuk dokumen izin.")
    return form.is_valid()


def isian_data(form):
    """cleaned_data tanpa berkas peta yang tidak diunggah ulang."""
    return {k: v for k, v in form.cleaned_data.items() if not (k == "peta_delineasi" and not v)}


class TerbitForm(forms.Form):
    """Validasi akhir dan TTE Kepala Dinas."""

    setuju = forms.BooleanField(
        label="Saya telah memeriksa hasil verifikasi dan kajian teknis, dan menandatangani izin ini "
        "secara elektronik.",
    )
    berkas_ttd = forms.FileField(
        label="Dokumen bertanda tangan dari aplikasi TTE lain (opsional)",
        required=False,
        validators=[validasi_berkas],
        help_text="Kosongkan untuk memakai dokumen ber-QR yang dibuat sistem.",
    )


class GantiDokumenIzinForm(forms.Form):
    berkas = forms.FileField(
        label="Pindaian dokumen izin bertanda tangan (PDF/JPG)", validators=[validasi_berkas]
    )


class CekStatusForm(forms.Form):
    nomor = forms.CharField(label="Nomor registrasi", max_length=24)
