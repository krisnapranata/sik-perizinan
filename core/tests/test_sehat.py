from django.test import TestCase
from django.urls import reverse

from perizinan.tests.dasar import DasarUji


class Sehat(TestCase):
    def test_ok_tanpa_login(self):
        r = self.client.get("/sehat/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok"})


class EmailGagalTercatat(TestCase):
    """Galat SMTP saat kirim OTP tidak boleh hilang tanpa jejak."""

    def test_galat_smtp_masuk_log(self):
        from unittest import mock

        from core.surel import kirim_setelah_commit

        with mock.patch("core.surel.send_mail", side_effect=OSError("SMTP mati")), \
                self.assertLogs("sik.email", level="ERROR") as log, \
                self.captureOnCommitCallbacks(execute=True):
            kirim_setelah_commit("Subjek", "Isi", ["a@uji.test"], "kode OTP")
        self.assertIn("kode OTP ke a@uji.test gagal", log.output[0])


class PanduanKhususAdmin(TestCase):
    """Halaman panduan hanya untuk Admin Sistem; peran lain ditolak, tamu diminta masuk."""

    def setUp(self):
        from akun.models import Peran, User

        self.admin = User.objects.create_user(email="adm@uji.test", password="x", nama="A", peran=Peran.ADMIN)
        self.lain = {
            peran: User.objects.create_user(email=f"{peran}@uji.test", password="x", nama=peran, peran=peran)
            for peran in (Peran.PEMOHON, Peran.PETUGAS, Peran.INSTANSI, Peran.PIMPINAN)
        }

    def test_tamu_diarahkan_ke_halaman_masuk(self):
        r = self.client.get("/panduan/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/akun/masuk/", r["Location"])

    def test_peran_selain_admin_ditolak_dan_tidak_melihat_menu(self):
        for peran, pengguna in self.lain.items():
            self.client.force_login(pengguna)
            self.assertEqual(self.client.get("/panduan/").status_code, 403, peran)
            self.assertNotContains(self.client.get("/statistik/"), 'href="/panduan/"')

    def test_admin_bisa_membaca_dan_melihat_menu(self):
        self.client.force_login(self.admin)
        r = self.client.get("/panduan/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Panduan Fitur SIDE SMART")
        self.assertContains(r, 'href="/panduan/"')


class PanduanIzin(DasarUji):
    """Menu Panduan izin: terbuka untuk publik dan semua peran, bagian peran sendiri disorot."""

    def test_publik_dan_semua_peran_bisa_membuka(self):
        url = reverse("panduan_izin")
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Kantah ATR/BPN")
        self.assertContains(r, "Kirim balasan ke DPMPTSP")
        self.assertContains(r, 'href="%s"' % url)  # menu publik
        for pengguna, bagian in ((self.pemohon.user, "pemohon"), (self.petugas, "petugas"),
                                 (self.penilai, "pupr"), (self.penilai_atr, "atr"), (self.pimpinan, "kadis")):
            self.client.force_login(pengguna)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.context["bagian_anda"], bagian, pengguna.email)
            self.assertContains(r, f'class="kartu bagian-anda" id="{bagian}"')
            self.assertContains(r, "Panduan izin</a>")  # menu sidebar

    def test_syarat_diambil_dari_jenis_izin(self):
        r = self.client.get(reverse("panduan_izin"))
        for syarat in self.kkpr.syarat.filter(aktif=True):
            self.assertContains(r, syarat.nama)
