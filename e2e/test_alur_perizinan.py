"""Uji end-to-end (browser sungguhan) alur proses perizinan sesuai alur-proses-perizinan.md.

Setiap peran masuk lewat halaman login di jendela browser sendiri dan menekan tombol yang sama
dengan pengguna asli:

    Pemohon -> DPMPTSP (verifikasi) -> Dinas PUPR (RTRW) -> Kantah ATR/BPN (PTP)
            -> Kepala Dinas (validasi + TTE) -> Pemohon unduh izin

Tidak ikut `manage.py test` biasa (lambat dan butuh browser). Jalankan:

    pip install -r requirements-dev.txt
    SIK_E2E=1 python manage.py test e2e

Browser: Google Chrome terpasang (channel "chrome"); bila tidak ada, Chromium bawaan Playwright
(`playwright install chromium`). Tampilkan browser: SIK_E2E_TAMPIL=1. Tangkapan layar halaman terakhir
tiap peran disimpan di e2e/hasil/ bila uji gagal, atau selalu dengan SIK_E2E_FOTO=1.
"""

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings

from akun.models import Instansi, Pemohon, Peran, User
from perizinan.models import JenisIzin, Permohonan, StatusPermohonan

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover - paket dev opsional
    sync_playwright = None

AKTIF = os.environ.get("SIK_E2E") == "1"
# Playwright menjalankan event loop di thread uji; ORM Django dipakai di thread yang sama.
if AKTIF:
    os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

S = StatusPermohonan
SANDI = "SandiE2E-9x!"
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
HASIL = Path(__file__).resolve().parent / "hasil"


@unittest.skipUnless(AKTIF, "Uji E2E: jalankan dengan SIK_E2E=1")
@unittest.skipIf(sync_playwright is None, "Paket playwright belum terpasang (requirements-dev.txt)")
class AlurPerizinanE2E(StaticLiveServerTestCase):
    # Live server = TransactionTestCase: tabel dikosongkan setelah tiap uji. Data awal dari migrasi
    # (instansi, kecamatan, jenis izin KKPR, syarat, template email) disimpan sekali lalu dipulihkan.
    DATA_AWAL = [
        "akun.Instansi", "basisdata.Kecamatan", "perizinan.JenisIzin", "perizinan.SyaratIzin",
        "perizinan.TemplateEmail",
    ]

    @classmethod
    def setUpClass(cls):
        from django.apps import apps
        from django.core import serializers

        cls._data_awal = serializers.serialize(
            "json", [o for m in cls.DATA_AWAL for o in apps.get_model(m).objects.all()]
        )
        cls._media = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media, DEBUG=True)
        cls._override.enable()
        super().setUpClass()
        cls._pw = sync_playwright().start()
        tampil = os.environ.get("SIK_E2E_TAMPIL") == "1"
        try:
            cls.browser = cls._pw.chromium.launch(channel="chrome", headless=not tampil)
        except Exception:
            cls.browser = cls._pw.chromium.launch(headless=not tampil)
        cls._pdf_dir = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)
        shutil.rmtree(cls._pdf_dir, ignore_errors=True)

    def setUp(self):
        from django.core import serializers

        if not JenisIzin.objects.exists():
            for obj in serializers.deserialize("json", self._data_awal):
                obj.save()
        self.pupr = Instansi.objects.get(singkatan="PUPR")
        self.atr = Instansi.objects.get(singkatan="ATR/BPN")
        self.kkpr = JenisIzin.objects.get(kode="KKPR-NB")

        def akun(email, nama, peran, **kolom):
            return User.objects.create_user(email=email, password=SANDI, nama=nama, peran=peran,
                                            **kolom)

        self.u_pemohon = akun("pemohon@e2e.test", "Baiq Uji", Peran.PEMOHON)
        Pemohon.objects.create(user=self.u_pemohon, tipe="perorangan", nama="Baiq Uji",
                               nik="5203010101900099", hp="081234567890", alamat="Selong")
        self.u_petugas = akun("petugas@e2e.test", "Petugas Uji", Peran.PETUGAS)
        self.u_pupr = akun("pupr@e2e.test", "Penilai PUPR", Peran.INSTANSI, instansi=self.pupr)
        self.u_atr = akun("atr@e2e.test", "Penilai ATR", Peran.INSTANSI, instansi=self.atr)
        self.u_kadis = akun("kadis@e2e.test", "Kepala Dinas Uji", Peran.PIMPINAN,
                            nip="197001012000031001")
        self._halaman = []

    def tearDown(self):
        simpan = not getattr(self._outcome, "success", True) or os.environ.get("SIK_E2E_FOTO") == "1"
        for i, (nama, page) in enumerate(self._halaman):
            if simpan:
                HASIL.mkdir(exist_ok=True)
                page.screenshot(path=str(HASIL / f"{self._testMethodName}-{i}-{nama}.png"),
                                full_page=True)
            page.context.close()

    # ---------- bantuan ----------

    def masuk(self, user):
        """Jendela browser baru per peran, masuk lewat halaman login."""
        context = self.browser.new_context(base_url=self.live_server_url, accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(15_000)
        self._halaman.append((user.email.split("@")[0], page))
        page.goto("/akun/masuk/")
        page.fill("#id_username", user.email)
        page.fill("#id_password", SANDI)
        page.get_by_role("button", name="Masuk").click()
        expect(page.locator(".sisi-bawah")).to_contain_text(user.nama)
        return page

    def buka(self, page, permohonan):
        page.goto(f"/permohonan/{permohonan.nomor_registrasi}/")

    def berkas_pdf(self, nama):
        path = Path(self._pdf_dir) / nama
        path.write_bytes(PDF)
        return str(path)

    def klik_dan_tunggu(self, page, locator):
        with page.expect_navigation():
            locator.click()

    def status(self, permohonan):
        permohonan.refresh_from_db()
        return permohonan.status

    def ajukan(self, page):
        """Langkah 1-2: pemohon mengisi formulir, mengunggah semua syarat, dan mengirim."""
        page.goto("/permohonan/baru/")
        page.select_option("#id_jenis_izin", str(self.kkpr.pk))
        self.klik_dan_tunggu(page, page.locator("main form button").last)
        p = Permohonan.objects.get(pemohon__user=self.u_pemohon, status=S.DRAF)

        page.fill("#id_lokasi_alamat", "Dusun Uji E2E")
        page.select_option("#id_kecamatan", label="Selong")
        page.fill("#id_kelurahan_nama", "Pancor")
        page.fill("#id_luas_tanah", "300")
        page.fill("#id_koordinat", "-8.65, 116.53")
        page.fill("#id_rencana_kegiatan", "Rumah tinggal")
        self.klik_dan_tunggu(page, page.get_by_role("button", name="Simpan formulir"))
        expect(page.locator("body")).to_contain_text("Formulir disimpan")

        for syarat in p.syarat_berlaku():
            page.get_by_label(f"Pilih berkas {syarat.nama}").set_input_files(
                self.berkas_pdf(f"{syarat.pk}.pdf")
            )
            form = page.locator("form", has=page.get_by_label(f"Pilih berkas {syarat.nama}"))
            self.klik_dan_tunggu(page, form.locator("button"))
            expect(page.locator("body")).to_contain_text(f"{syarat.nama} berhasil diunggah")

        self.klik_dan_tunggu(page, page.get_by_role("button", name="Kirim permohonan"))
        expect(page.locator("body")).to_contain_text("Permohonan terkirim")
        self.assertEqual(self.status(p), S.DIAJUKAN)
        return p

    def petugas_tandai_sesuai(self, page, p):
        self.buka(page, p)
        jumlah = page.locator("button[name=status_cek][value=sesuai]").count()
        self.assertGreater(jumlah, 0)
        for i in range(jumlah):
            self.klik_dan_tunggu(page, page.locator("button[name=status_cek][value=sesuai]").nth(i))
        self.assertFalse(p.dokumen.exclude(status_cek="sesuai").exists())

    def petugas_teruskan(self, page, p):
        """Langkah 3-5: lengkap -> diteruskan ke Dinas PUPR."""
        self.petugas_tandai_sesuai(page, p)
        self.klik_dan_tunggu(page, page.locator("button[name=aksi][value=teruskan]"))
        expect(page.locator("body")).to_contain_text("Keputusan tersimpan")
        self.assertEqual(self.status(p), S.PENILAIAN_TEKNIS)

    def nilai(self, page, p, hasil, teks, tombol):
        self.buka(page, p)
        page.locator(f"input[name=hasil][value={hasil}]").check()
        page.fill("#id_rekomendasi", teks)
        self.klik_dan_tunggu(page, page.get_by_role("button", name=tombol))
        expect(page.locator("body")).to_contain_text("Hasil penilaian tersimpan")

    # ---------- skenario ----------

    def test_alur_lengkap_sampai_pemohon_mengunduh_izin(self):
        pemohon = self.masuk(self.u_pemohon)
        p = self.ajukan(pemohon)
        expect(pemohon.locator(".langkah")).to_contain_text("Verifikasi administrasi DPMPTSP")

        # 3-5. DPMPTSP: antrean -> verifikasi -> teruskan ke PUPR.
        petugas = self.masuk(self.u_petugas)
        petugas.goto("/antrean/")
        expect(petugas.locator("main")).to_contain_text(p.nomor_registrasi)
        self.petugas_teruskan(petugas, p)

        # 6-7. Dinas PUPR: sesuai RTRW -> surat permohonan PTP ke Kantah ATR/BPN.
        pupr = self.masuk(self.u_pupr)
        pupr.goto("/antrean/")
        expect(pupr.locator("main")).to_contain_text(p.nomor_registrasi)
        self.buka(pupr, p)
        expect(pupr.locator("main")).to_contain_text("Verifikasi tata ruang (RTRW)")
        expect(pupr.locator("#id_instansi_lanjut")).to_have_value(str(self.atr.pk))
        if os.environ.get("SIK_E2E_FOTO") == "1":
            HASIL.mkdir(exist_ok=True)
            pupr.screenshot(path=str(HASIL / "pupr-form.png"), full_page=True)
        pupr.locator("#id_berkas").set_input_files(self.berkas_pdf("surat-ptp.pdf"))
        self.nilai(pupr, p, "memenuhi", "Lokasi sesuai RTRW. Mohon PTP.", "Simpan penilaian")
        self.assertEqual(self.status(p), S.KAJIAN_PERTANAHAN)
        self.assertEqual(p.instansi_penilai, self.atr)

        # 8. Kantah ATR/BPN: menyampaikan hasil PTP ke DPMPTSP.
        atr = self.masuk(self.u_atr)
        atr.goto("/antrean/")
        expect(atr.locator("main")).to_contain_text(p.nomor_registrasi)
        self.nilai(atr, p, "memenuhi", "PTP: dapat dipertimbangkan.", "Sampaikan hasil PTP")
        self.assertEqual(self.status(p), S.DISETUJUI)

        # Petugas tidak bisa menandatangani.
        self.buka(petugas, p)
        expect(petugas.get_by_role("button", name="Validasi dan tandatangani")).to_have_count(0)

        # 9. Kepala Dinas: validasi akhir dan TTE.
        kadis = self.masuk(self.u_kadis)
        kadis.goto("/antrean/")
        expect(kadis.locator("main")).to_contain_text(p.nomor_registrasi)
        self.buka(kadis, p)
        expect(kadis.locator("main")).to_contain_text("Pertimbangan Teknis Pertanahan (PTP)")
        if os.environ.get("SIK_E2E_FOTO") == "1":
            HASIL.mkdir(exist_ok=True)
            kadis.screenshot(path=str(HASIL / "kadis-sebelum-tte.png"), full_page=True)
        kadis.locator("#id_setuju").check()
        self.klik_dan_tunggu(kadis, kadis.get_by_role("button", name="Validasi dan tandatangani"))
        expect(kadis.locator("body")).to_contain_text("Izin divalidasi, ditandatangani, dan terbit")
        self.assertEqual(self.status(p), S.TERBIT)
        self.assertEqual(p.izin_terbit.ditandatangani_oleh, self.u_kadis)

        # 10. Pemohon: status Terbit, unduh Surat Izin Non-Berusaha, cek keaslian QR.
        self.buka(pemohon, p)
        expect(pemohon.locator(".lencana.terbit").first).to_be_visible()
        expect(pemohon.locator(".langkah li.sah")).to_have_count(6)
        with pemohon.expect_download() as unduhan:
            pemohon.get_by_role("link", name="Unduh izin").click()
        isi = Path(unduhan.value.path()).read_bytes()
        self.assertTrue(isi.startswith(b"%PDF"))
        pemohon.goto(f"/verifikasi/{p.izin_terbit.kode_verifikasi}/")
        expect(pemohon.locator("main")).to_contain_text(p.izin_terbit.nomor_izin)

        # Cek status publik tanpa login.
        publik = self.browser.new_page(base_url=self.live_server_url)
        self._halaman.append(("publik", publik))
        publik.goto(f"/cek-status/?nomor={p.nomor_registrasi}")
        expect(publik.locator("main")).to_contain_text("Validasi akhir dan TTE Kepala Dinas")
        expect(publik.locator("main")).not_to_contain_text(self.u_kadis.nama)

    def test_cabang_perbaikan_dan_revisi_rencana_lokasi(self):
        pemohon = self.masuk(self.u_pemohon)
        p = self.ajukan(pemohon)

        # 4. Tidak lengkap: dikembalikan ke pemohon via sistem.
        petugas = self.masuk(self.u_petugas)
        self.buka(petugas, p)
        petugas.fill("#catatan", "KTP buram, unggah ulang.")
        self.klik_dan_tunggu(petugas, petugas.locator("button[name=aksi][value=minta_perbaikan]"))
        self.assertEqual(self.status(p), S.PERLU_PERBAIKAN)

        self.buka(pemohon, p)
        expect(pemohon.locator(".peringatan").first).to_contain_text("KTP buram")
        ktp = p.syarat_berlaku().get(nama="KTP pemohon")
        pemohon.get_by_label("Pilih berkas KTP pemohon").set_input_files(self.berkas_pdf("ktp.pdf"))
        form = pemohon.locator("form", has=pemohon.get_by_label("Pilih berkas KTP pemohon"))
        self.klik_dan_tunggu(pemohon, form.locator("button"))
        self.assertTrue(p.dokumen.filter(syarat=ktp, status_cek="belum").exists())
        self.klik_dan_tunggu(pemohon, pemohon.get_by_role("button", name="Kirim permohonan"))
        self.assertEqual(self.status(p), S.DIAJUKAN)

        # 5. Lengkap -> PUPR; 7. tidak sesuai -> revisi rencana lokasi.
        self.petugas_teruskan(petugas, p)
        pupr = self.masuk(self.u_pupr)
        self.nilai(pupr, p, "revisi", "Geser lokasi keluar sempadan sungai.", "Simpan penilaian")
        self.assertEqual(self.status(p), S.PERLU_PERBAIKAN)

        self.buka(pemohon, p)
        expect(pemohon.locator(".peringatan").first).to_contain_text("sempadan sungai")
        pemohon.fill("#id_koordinat", "-8.66, 116.54")
        self.klik_dan_tunggu(pemohon, pemohon.get_by_role("button", name="Simpan formulir"))
        self.klik_dan_tunggu(pemohon, pemohon.get_by_role("button", name="Kirim permohonan"))
        self.assertEqual(self.status(p), S.DIAJUKAN)
        self.assertEqual(p.koordinat, "-8.66, 116.54")

        # Putaran kedua kembali melewati DPMPTSP lalu PUPR.
        self.petugas_teruskan(petugas, p)
        self.buka(pupr, p)
        expect(pupr.locator("main")).to_contain_text("Simpan penilaian")

    def test_tidak_sesuai_tata_ruang_ditolak(self):
        pemohon = self.masuk(self.u_pemohon)
        p = self.ajukan(pemohon)
        petugas = self.masuk(self.u_petugas)
        self.petugas_teruskan(petugas, p)
        pupr = self.masuk(self.u_pupr)
        self.nilai(pupr, p, "tidak_memenuhi", "Lokasi di kawasan lindung.", "Simpan penilaian")
        self.assertEqual(self.status(p), S.DITOLAK)
        self.buka(pemohon, p)
        expect(pemohon.locator(".peringatan").first).to_contain_text("kawasan lindung")
        expect(pemohon.get_by_role("button", name="Kirim permohonan")).to_have_count(0)

    def test_kepala_dinas_menolak_setelah_ptp_tidak_mendukung(self):
        pemohon = self.masuk(self.u_pemohon)
        p = self.ajukan(pemohon)
        petugas = self.masuk(self.u_petugas)
        self.petugas_teruskan(petugas, p)
        pupr = self.masuk(self.u_pupr)
        self.nilai(pupr, p, "memenuhi", "Sesuai RTRW.", "Simpan penilaian")
        atr = self.masuk(self.u_atr)
        self.nilai(atr, p, "tidak_memenuhi", "Tanah dalam sengketa.", "Sampaikan hasil PTP")
        self.assertEqual(self.status(p), S.DISETUJUI)

        kadis = self.masuk(self.u_kadis)
        self.buka(kadis, p)
        expect(kadis.locator(".peringatan").first).to_contain_text("Tanah dalam sengketa")
        kadis.fill("#catatan-tolak", "Hasil PTP tidak mendukung penerbitan.")
        self.klik_dan_tunggu(kadis, kadis.get_by_role("button", name="Tolak permohonan"))
        self.assertEqual(self.status(p), S.DITOLAK)
        self.buka(pemohon, p)
        expect(pemohon.locator("main")).to_contain_text(re.compile("tidak mendukung penerbitan"))
