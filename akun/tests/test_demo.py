"""Data demo di production: nomor izin terpisah, reset, dan hapus tidak boleh menyentuh data asli."""

from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import override_settings

from akun import demo
from akun.skenario_demo import SKENARIO
from akun.management.commands.buat_akun_demo import INVESTASI_CONTOH
from akun.models import User
from basisdata.models import IzinNonOSS, Kecamatan
from investasi.models import PeluangInvestasi
from perizinan import services
from perizinan.models import (
    Aksi,
    HasilPenilaian,
    PenomoranIzin,
    Permohonan,
    RiwayatVerifikasi,
    StatusCek,
)
from perizinan.tests.dasar import DasarUji, surat

SANDI = "Presentasi-Lotim-2026"


def demo_cmd(*args, **kw):
    call_command("buat_akun_demo", *args, password=SANDI, ya=True, stdout=StringIO(), **kw)


class DataDemo(DasarUji):
    def _permohonan_demo(self):
        """Permohonan demo yang baru diajukan dan belum disentuh petugas."""
        return Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO, status="diajukan",
                                         dokumen__status_cek="belum").distinct().order_by("-pk").first()

    def _terbitkan_demo(self):
        p = self._permohonan_demo()
        petugas = User.objects.get(email="petugas@sik.test")
        for d in p.dokumen.all():
            services.cek_dokumen(d, StatusCek.SESUAI, petugas)
        if p.jenis_izin.perlu_kajian_teknis:
            services.proses(p, Aksi.TERUSKAN, petugas, surat=surat())
            pupr = User.objects.get(email="pupr@sik.test")
            atr = User.objects.get(email="atrbpn@sik.test")
            for penilai in (pupr, atr):
                p.refresh_from_db()
                self.cek_instansi(p, penilai)
                services.nilai(p, penilai, HasilPenilaian.MEMENUHI, "Rekaan.", surat=surat())
            p.refresh_from_db()
            services.nilai(p, pupr, HasilPenilaian.MEMENUHI, "Rekaan.", surat=surat())
        else:
            services.proses(p, Aksi.SETUJUI, petugas)
        p.refresh_from_db()
        services.terbitkan(p, User.objects.get(email="pimpinan@sik.test"))
        p.refresh_from_db()
        return p

    def test_skenario_mencakup_semua_status_dan_alur_bersurat(self):
        from django.core import mail
        from django.utils import timezone

        from perizinan.models import StatusPermohonan, Surat

        with self.captureOnCommitCallbacks(execute=True):
            demo_cmd()
        self.assertEqual(mail.outbox, [])  # data demo tidak mengirim email
        semua = Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO)
        self.assertEqual(set(semua.values_list("status", flat=True)), set(StatusPermohonan.values))
        terbit = semua.filter(status="terbit")
        self.assertEqual(terbit.count(), 2)
        for p in terbit:
            self.assertTrue(p.izin_terbit.nomor_izin.startswith("DEMO-"))
            self.assertTrue(p.izin_terbit.berkas.read().startswith(b"%PDF"))
            self.assertEqual(list(p.surat.values_list("jenis", flat=True)),
                             ["permohonan_pupr", "permohonan_ptp", "balasan_ptp", "balasan_pupr"])
            self.assertTrue(p.data_teknis.peta_delineasi)
            self.assertTrue(p.data_teknis.koordinat_disetujui)
        # Waktu dimundurkan: pengajuan tersebar ke belakang, ada yang lewat batas layanan.
        sekarang = timezone.now()
        self.assertFalse(RiwayatVerifikasi.objects.filter(permohonan__in=semua, waktu__gt=sekarang).exists())
        self.assertTrue(any(p.batas_layanan and p.batas_layanan < sekarang
                            for p in semua.filter(status="penilaian_teknis")))
        self.assertTrue(Surat.objects.filter(permohonan__in=semua, dibaca_pada__isnull=True).exists())
        # Riwayat berurutan menurut waktu untuk setiap permohonan.
        for p in semua:
            waktu = list(p.riwayat.order_by("pk").values_list("waktu", flat=True))
            self.assertEqual(waktu, sorted(waktu), p.rencana_kegiatan)

    def test_nama_contoh_investasi_sama_dengan_penanda(self):
        self.assertEqual(tuple(d["nama"] for d in INVESTASI_CONTOH), demo.NAMA_INVESTASI_CONTOH)

    def test_izin_demo_tidak_memakai_nomor_resmi(self):
        demo_cmd()
        sebelum = list(PenomoranIzin.objects.values_list("jenis_izin_id", "tahun", "terakhir"))
        p = self._terbitkan_demo()
        self.assertEqual(p.izin_terbit.nomor_izin, f"DEMO-{p.nomor_registrasi}")
        self.assertEqual(list(PenomoranIzin.objects.values_list("jenis_izin_id", "tahun", "terakhir")), sebelum)

    def test_reset_kembali_ke_awal_tanpa_menyentuh_data_asli(self):
        asli = self.terbit()  # permohonan pemohon sungguhan (rekaan uji) sampai terbit
        riwayat_asli = RiwayatVerifikasi.objects.filter(permohonan=asli).count()
        investasi_asli = PeluangInvestasi.objects.create(
            nama="Investasi asli", tingkat="potensi", sektor="pertanian",
            kecamatan=Kecamatan.objects.get(nama="Selong"), deskripsi="Bukan contoh",
        )
        demo_cmd()
        self._terbitkan_demo()

        demo_cmd("--reset")

        self.assertEqual(self._permohonan_demo().status, "diajukan")
        self.assertEqual(Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO).count(),
                         len(SKENARIO))
        # Hanya catatan Database NonOSS bawaan skenario (2 terbit + 2 ditolak), tanpa sisa sebelum reset.
        self.assertEqual(IzinNonOSS.objects.filter(permohonan__pemohon__user__email=demo.EMAIL_PEMOHON_DEMO).count(), 4)
        self.assertEqual(PeluangInvestasi.objects.filter(nama__in=demo.NAMA_INVESTASI_CONTOH).count(), 3)
        # Data asli utuh.
        asli.refresh_from_db()
        self.assertEqual(asli.status, "terbit")
        self.assertEqual(RiwayatVerifikasi.objects.filter(permohonan=asli).count(), riwayat_asli)
        self.assertTrue(IzinNonOSS.objects.filter(permohonan=asli).exists())
        self.assertTrue(PeluangInvestasi.objects.filter(pk=investasi_asli.pk).exists())

    def test_hapus_membuang_data_demo_dan_menonaktifkan_akun(self):
        asli = self.terkirim()
        demo_cmd()
        call_command("buat_akun_demo", "--hapus", ya=True, stdout=StringIO())
        self.assertFalse(Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO).exists())
        self.assertFalse(PeluangInvestasi.objects.filter(nama__in=demo.NAMA_INVESTASI_CONTOH).exists())
        self.assertFalse(User.objects.filter(email__in=demo.EMAIL_DEMO, is_active=True).exists())
        self.assertTrue(Permohonan.objects.filter(pk=asli.pk).exists())
        # --reset mengaktifkan kembali.
        demo_cmd("--reset")
        self.assertEqual(User.objects.filter(email__in=demo.EMAIL_DEMO, is_active=True).count(), 6)

    def test_production_reset_tanpa_konfirmasi_ditolak(self):
        demo_cmd()
        with mock.patch("sys.stdin.isatty", return_value=False), self.assertRaises(CommandError):
            call_command("buat_akun_demo", "--reset", password=SANDI, stdout=StringIO())
        self.assertTrue(Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO).exists())

    @override_settings(DEBUG=True)
    def test_lokal_reset_tanpa_konfirmasi(self):
        call_command("buat_akun_demo", stdout=StringIO())
        call_command("buat_akun_demo", "--reset", stdout=StringIO())
        self.assertEqual(Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO).count(),
                         len(SKENARIO))


class DokumenDemoTidakTerbacaAsli(DasarUji):
    """Data demo boleh ada di production: dokumennya bertanda CONTOH dan QR-nya tidak menyatakan asli."""

    def test_qr_izin_demo_bukan_asli_dan_tanda_tangan_akun_demo(self):
        from django.urls import reverse

        User.objects.create_user(email="kadis.asli@uji.test", password="x", nama="Kadis Sungguhan",
                                 peran="pimpinan")  # Kepala Dinas sungguhan, dibuat lebih dulu
        demo_cmd()
        izin = Permohonan.objects.filter(pemohon__user__email=demo.EMAIL_PEMOHON_DEMO, status="terbit").first()
        r = self.client.get(reverse("perizinan:verifikasi_izin", args=[izin.izin_terbit.kode_verifikasi]))
        self.assertContains(r, "Dokumen contoh, bukan izin yang sah")
        self.assertNotContains(r, "Asli")
        self.assertEqual(izin.izin_terbit.ditandatangani_oleh.email, "pimpinan@sik.test")
        asli = self.terbit()
        r = self.client.get(reverse("perizinan:verifikasi_izin", args=[asli.izin_terbit.kode_verifikasi]))
        self.assertContains(r, "Asli")
        self.assertNotContains(r, "Dokumen contoh")

    def test_surat_demo_ditandatangani_kepala_dinas_demo(self):
        from unittest import mock

        from perizinan import surat as modul_surat

        demo_cmd()
        with mock.patch.object(modul_surat, "penandatangan_dpmptsp", side_effect=AssertionError(
                "surat demo tidak boleh memakai Kepala Dinas aktif pertama")):
            call_command("buat_akun_demo", "--reset", password=SANDI, ya=True, stdout=StringIO())
