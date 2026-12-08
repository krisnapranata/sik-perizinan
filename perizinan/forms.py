from django import forms

from akun.models import Instansi
from core.validators import validasi_berkas
from perizinan.models import HasilPenilaian, JenisIzin, Permohonan, TahapPenilaian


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
        ]
        widgets = {
            "lokasi_alamat": forms.Textarea(attrs={"rows": 2}),
            "rencana_kegiatan": forms.Textarea(attrs={"rows": 3}),
            "luas_tanah": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nama in ("lokasi_alamat", "kecamatan", "rencana_kegiatan"):
            self.fields[nama].required = True


class UnggahDokumenForm(forms.Form):
    berkas = forms.FileField(label="Berkas (PDF/JPG, maks. 5 MB)", validators=[validasi_berkas])


class TeruskanForm(forms.Form):
    instansi = forms.ModelChoiceField(
        Instansi.objects.filter(aktif=True), label="Instansi teknis tujuan", required=False
    )


H = HasilPenilaian
PILIHAN_HASIL = {
    TahapPenilaian.TATA_RUANG: [
        (H.MEMENUHI, "Sesuai tata ruang (RTRW): kirim surat permohonan PTP ke Kantah ATR/BPN"),
        (H.REVISI, "Perlu revisi rencana lokasi: kembalikan ke pemohon"),
        (H.TIDAK_MEMENUHI, "Tidak sesuai tata ruang: tolak permohonan"),
    ],
    TahapPenilaian.PERTANAHAN: [
        (H.MEMENUHI, "PTP: dapat dipertimbangkan"),
        (H.TIDAK_MEMENUHI, "PTP: tidak dapat dipertimbangkan"),
    ],
}
LABEL_BERKAS = {
    TahapPenilaian.TATA_RUANG: "Surat permohonan PTP / berita acara kajian (opsional, PDF/JPG)",
    TahapPenilaian.PERTANAHAN: "Dokumen hasil PTP (opsional, PDF/JPG)",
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
        if tahap == TahapPenilaian.TATA_RUANG:
            self.fields["rekomendasi"].label = "Hasil kajian tata ruang / alasan"
            if permohonan is not None:
                self.fields["instansi_lanjut"].initial = permohonan.jenis_izin.instansi_pertanahan_id
                self.fields["instansi_lanjut"].queryset = Instansi.objects.filter(aktif=True).exclude(
                    pk=permohonan.instansi_penilai_id
                )
        else:
            del self.fields["instansi_lanjut"]
            self.fields["rekomendasi"].label = "Hasil Pertimbangan Teknis Pertanahan"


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
