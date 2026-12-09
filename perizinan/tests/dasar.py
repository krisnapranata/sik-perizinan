"""Data uji rekaan. Jangan pernah memakai data pemohon sungguhan."""

import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from akun.models import Instansi, Pemohon, Peran, User
from basisdata.models import Kecamatan
from perizinan import services
from perizinan.forms import FormulirForm
from perizinan.models import Aksi, HasilPenilaian, JenisIzin, StatusCek, SyaratIzin

PDF = b"%PDF-1.4 uji"
SANDI = "SandiUji-9x!"


def berkas(nama="uji.pdf", isi=PDF):
    return SimpleUploadedFile(nama, isi, content_type="application/pdf")


def surat(nomor="500.16.7.4/1/PM/12/2026", **kw):
    """Isian surat keluar rekaan (mode semi otomatis: berkas bertanda tangan diunggah)."""
    from datetime import date

    return {"nomor": nomor, "tanggal": date(2026, 12, 9), "perihal": "", "berkas": berkas("surat.pdf"), **kw}


def buat_pemohon(email, tipe="perorangan"):
    user = User.objects.create_user(email=email, password=SANDI, nama=email)
    return Pemohon.objects.create(
        user=user,
        tipe=tipe,
        nama=f"Pemohon {email}",
        nik="1234567890123456",
        hp="081234567890",
        alamat="Alamat rekaan",
    )


FORMULIR = {
    "lokasi_alamat": "Dusun Rekaan",
    "kelurahan_nama": "Desa Uji",
    "luas_tanah": "250.5",
    "koordinat": "-8.65, 116.53",
    "rencana_kegiatan": "Rumah tinggal",
}


class DasarUji(TestCase):
    @classmethod
    def setUpClass(cls):
        cls._media = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        def akun(email, peran, **kolom):
            return User.objects.create_user(
                email=email, password=SANDI, nama=email.split("@")[0], peran=peran, **kolom
            )

        cls.pupr = Instansi.objects.get(singkatan="PUPR")
        cls.bappeda = Instansi.objects.get(singkatan="Bappeda")
        cls.atr = Instansi.objects.get(singkatan="ATR/BPN")
        cls.petugas = akun("petugas@uji.test", Peran.PETUGAS)
        cls.petugas_lain = akun("petugas2@uji.test", Peran.PETUGAS)
        cls.penilai = akun("pupr@uji.test", Peran.INSTANSI, instansi=cls.pupr)
        cls.penilai_lain = akun("bappeda@uji.test", Peran.INSTANSI, instansi=cls.bappeda)
        cls.penilai_atr = akun("atr@uji.test", Peran.INSTANSI, instansi=cls.atr)
        cls.pimpinan = akun("pimpinan@uji.test", Peran.PIMPINAN, nip="197001012000031001")
        cls.admin_sistem = akun("admin@uji.test", Peran.ADMIN)
        cls.pemohon = buat_pemohon("a@uji.test")
        cls.pemohon_lain = buat_pemohon("b@uji.test")
        cls.selong = Kecamatan.objects.get(nama="Selong")
        cls.kkpr = JenisIzin.objects.get(kode="KKPR-NB")  # perlu kajian PUPR lalu PTP ATR/BPN
        cls.sederhana = JenisIzin.objects.create(nama="Izin Sederhana Uji", kode="UJI", sla_hari=5)
        SyaratIzin.objects.create(jenis_izin=cls.sederhana, nama="KTP pemohon")

    def draf(self, pemohon=None, jenis=None):
        pemohon = pemohon or self.pemohon
        p = services.buat_permohonan(pemohon, jenis or self.kkpr, pemohon.user)
        form = FormulirForm({**FORMULIR, "kecamatan": self.selong.pk}, instance=p)
        assert form.is_valid(), form.errors
        services.simpan_formulir(p, form, pemohon.user)
        for syarat in p.syarat_berlaku():
            services.unggah_dokumen(p, syarat, berkas(), pemohon.user)
        p.refresh_from_db()
        return p

    def terkirim(self, **kw):
        p = self.draf(**kw)
        return services.kirim(p, p.pemohon.user)

    def setujui_dokumen(self, p):
        for d in p.dokumen.all():
            services.cek_dokumen(d, StatusCek.SESUAI, self.petugas)

    def cek_instansi(self, p, penilai, status=StatusCek.SESUAI, catatan=""):
        """Dinas PUPR / Kantah ATR/BPN memeriksa ulang semua dokumen pemohon."""
        for d in p.dokumen.all():
            services.cek_dokumen_instansi(d, status, penilai, catatan)

    def dinilai(self, **kw):
        """Surat permohonan DPMPTSP sudah dikirim; menunggu verifikasi tata ruang Dinas PUPR."""
        p = self.terkirim(**kw)
        self.setujui_dokumen(p)
        services.proses(p, Aksi.TERUSKAN, self.petugas, surat=surat())
        p.refresh_from_db()
        return p

    def di_pertanahan(self, **kw):
        """Dinas PUPR menyatakan sesuai tata ruang dan mengirim surat permohonan PTP ke Kantah ATR/BPN."""
        p = self.dinilai(**kw)
        self.cek_instansi(p, self.penilai)
        services.nilai(p, self.penilai, HasilPenilaian.MEMENUHI, "Sesuai RTRW.", surat=surat("PU/1"))
        p.refresh_from_db()
        return p

    def di_tanggapan(self, hasil=HasilPenilaian.MEMENUHI, **kw):
        """Kantah ATR/BPN mengirim surat balasan PTP ke Dinas PUPR."""
        p = self.di_pertanahan(**kw)
        self.cek_instansi(p, self.penilai_atr)
        services.nilai(p, self.penilai_atr, hasil, "PTP dapat dipertimbangkan.", surat=surat("ATR/1"))
        p.refresh_from_db()
        return p

    def disetujui(self, hasil=HasilPenilaian.MEMENUHI, **kw):
        """Dinas PUPR mengirim balasan ke DPMPTSP; menunggu validasi akhir Kepala Dinas."""
        p = self.di_tanggapan(**kw)
        services.nilai(p, self.penilai, hasil, "Balasan PUPR.", surat=surat("PU/2"))
        p.refresh_from_db()
        return p

    def terbit(self, **kw):
        p = self.disetujui(**kw)
        services.terbitkan(p, self.pimpinan)
        p.refresh_from_db()
        return p
