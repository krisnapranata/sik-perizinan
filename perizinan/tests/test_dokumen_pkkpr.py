"""Dokumen izin format PKKPR: isian data teknis per tahap, isi dokumen, pratinjau draf."""

from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image as GambarPIL

from perizinan import services
from perizinan.dokumen_pkkpr import isi_dokumen
from perizinan.forms import FormulirForm
from perizinan.models import (
    DataTeknis,
    HasilPenilaian,
    IzinTerbit,
    Keputusan,
    StatusPermohonan,
)
from perizinan.tests.dasar import DasarUji, berkas, surat


def isian_surat(nomor="PU/1"):
    return {"surat-nomor": nomor, "surat-tanggal": "2026-12-09", "surat-berkas": berkas("surat.pdf")}

S = StatusPermohonan


def jpg(nama="peta.jpg"):
    keluaran = BytesIO()
    GambarPIL.new("RGB", (40, 30), "white").save(keluaran, "JPEG")
    return SimpleUploadedFile(nama, keluaran.getvalue(), content_type="image/jpeg")


def url(nama, p):
    return reverse(f"perizinan:{nama}", args=[p.nomor_registrasi])


class IsianDataTeknis(DasarUji):
    def test_pupr_sesuai_wajib_mengisi_peruntukan(self):
        p = self.dinilai()
        self.cek_instansi(p, self.penilai)
        self.client.force_login(self.penilai)
        self.client.post(url("nilai", p), {"hasil": "memenuhi", "rekomendasi": "Sesuai RTRW.",
                                           "instansi_lanjut": self.atr.pk, **isian_surat()})
        p.refresh_from_db()
        self.assertEqual(p.status, S.PENILAIAN_TEKNIS)

        self.client.post(url("nilai", p), {
            "hasil": "memenuhi", "rekomendasi": "Sesuai RTRW.", "instansi_lanjut": self.atr.pk,
            "dt-peruntukan_ruang": "Kawasan Pertanian (P)", "dt-kdb_maks": "60%", "dt-klb_maks": "1,8",
            "dt-persyaratan_pelaksanaan": "Kawasan Pertanian\nPembangunan Sumur Bor",
            "dt-peta_delineasi": jpg(), **isian_surat(),
        })
        p.refresh_from_db()
        self.assertEqual(p.status, S.KAJIAN_PERTANAHAN)
        self.assertEqual(p.data_teknis.peruntukan_ruang, "Kawasan Pertanian (P)")
        self.assertEqual(p.data_teknis.kdb_maks, "60%")
        self.assertTrue(p.data_teknis.peta_delineasi)

    def test_pupr_revisi_tidak_wajib_mengisi_data(self):
        p = self.dinilai()
        self.client.force_login(self.penilai)
        self.client.post(url("nilai", p), {"hasil": "revisi", "rekomendasi": "Geser lokasi."})
        p.refresh_from_db()
        self.assertEqual(p.status, S.PERLU_PERBAIKAN)

    def test_peta_harus_gambar(self):
        p = self.dinilai()
        self.client.force_login(self.penilai)
        self.client.post(url("nilai", p), {
            "hasil": "memenuhi", "rekomendasi": "Sesuai.", "instansi_lanjut": self.atr.pk,
            "dt-peruntukan_ruang": "Kawasan Pertanian (P)", "dt-peta_delineasi": berkas("peta.pdf"),
        })
        p.refresh_from_db()
        self.assertEqual(p.status, S.PENILAIAN_TEKNIS)

    def test_atr_wajib_nomor_tanggal_luas_ptp_dan_data_pupr_tetap(self):
        p = self.di_pertanahan()
        DataTeknis.objects.create(permohonan=p, peruntukan_ruang="Kawasan Pertanian (P)")
        self.cek_instansi(p, self.penilai_atr)
        self.client.force_login(self.penilai_atr)
        self.client.post(url("nilai", p), {"hasil": "memenuhi", "rekomendasi": "Dapat dipertimbangkan.",
                                           "dt-luas_disetujui": "161", **isian_surat("ATR/1")})
        p.refresh_from_db()
        self.assertEqual(p.status, S.KAJIAN_PERTANAHAN)

        isian = {
            "hasil": "memenuhi", "rekomendasi": "Dapat dipertimbangkan.", "dt-nomor_ptp": "116/2026",
            "dt-tanggal_ptp": "2026-07-31", "dt-luas_disetujui": "161",
            "dt-koordinat_disetujui": "116.42865, -8.56289\nbukan koordinat", **isian_surat("ATR/1"),
        }
        self.client.post(url("nilai", p), isian)
        p.refresh_from_db()
        self.assertEqual(p.status, S.KAJIAN_PERTANAHAN)
        isian["dt-koordinat_disetujui"] = "116.42865, -8.56289\n116.42863 -8.56303\n"
        isian["surat-berkas"] = berkas("surat.pdf")
        self.client.post(url("nilai", p), isian)
        p.refresh_from_db()
        self.assertEqual(p.status, S.TANGGAPAN_PUPR)
        data = p.data_teknis
        self.assertEqual((data.nomor_ptp, data.tanggal_ptp), ("116/2026", date(2026, 7, 31)))
        self.assertEqual(data.peruntukan_ruang, "Kawasan Pertanian (P)")
        self.assertEqual(data.titik_koordinat(), [("116.42865", "-8.56289"), ("116.42863", "-8.56303")])

    def test_kadis_mengisi_keputusan_dan_fpr(self):
        p = self.disetujui()
        self.client.force_login(self.pimpinan)
        self.client.post(url("terbit", p), {
            "setuju": "on", "dt-keputusan": Keputusan.SEBAGIAN, "dt-nomor_fpr": "600.3.3.1/55/PU-FPR/XI/2026",
            "dt-tanggal_fpr": "2026-11-09", "dt-perihal_fpr": "Tindak lanjut penerbitan KKPR",
        })
        p.refresh_from_db()
        self.assertEqual(p.status, S.TERBIT)
        self.assertEqual(p.data_teknis.keputusan, Keputusan.SEBAGIAN)
        self.assertTrue(p.izin_terbit.berkas.read().startswith(b"%PDF"))

    def test_jenis_izin_umum_tanpa_isian_pkkpr(self):
        p = self.terkirim(jenis=self.sederhana)
        self.assertNotIn("bertindak_atas_nama", FormulirForm(instance=p).fields)
        self.assertIn("bertindak_atas_nama", FormulirForm(instance=self.terkirim(pemohon=self.pemohon_lain)).fields)


class IsiDokumen(DasarUji):
    def _izin(self, **data):
        p = self.disetujui()
        DataTeknis.objects.create(permohonan=p, **data)
        p.refresh_from_db()
        return IzinTerbit(permohonan=p, nomor_izin="500.16.7.4/9/PM/12/2026", tanggal_terbit=date(2026, 12, 9),
                          ditandatangani_oleh=self.pimpinan)

    def test_isi_mengikuti_format_pkkpr(self):
        izin = self._izin(
            peruntukan_ruang="Kawasan Pertanian (P)", kdb_maks="60%", kdh_min="30%",
            persyaratan_pelaksanaan="Kawasan Pertanian", nomor_ptp="116/2026", tanggal_ptp=date(2026, 7, 31),
            luas_disetujui=161, koordinat_disetujui="116.1, -8.1\n116.2, -8.2",
            nomor_fpr="55/FPR/2026", tanggal_fpr=date(2026, 11, 9),
        )
        isi = isi_dokumen(izin)
        self.assertEqual(isi["judul"][0], "PERSETUJUAN KESESUAIAN KEGIATAN PEMANFAATAN RUANG")
        self.assertIn("Cipta Kerja", isi["dasar_hukum"])
        ketentuan = dict(isi["ketentuan"])
        self.assertEqual(ketentuan["Luas Tanah yang disetujui"], "161 m²")
        self.assertEqual(ketentuan["Koordinat Geografis yang disetujui"], "Terlampir")
        self.assertIn("Nomor: 116/2026, tanggal 31 Juli 2026;", isi["pertimbangan"][-2])
        self.assertIn("55/FPR/2026 Tanggal 9 November 2026", isi["pertimbangan"][-1])
        self.assertIn("Nomor 116/2026", isi["persyaratan"][-1])
        self.assertEqual(len(isi["ketentuan_lainnya"]), 11)
        self.assertEqual(len(isi["tembusan"]), 8)
        self.assertEqual(isi["penanda"]["nip"], "197001012000031001")
        self.assertEqual(len(isi["titik"]), 2)

    def test_pdf_terbentuk_beberapa_halaman_dengan_peta(self):
        from perizinan.dokumen_izin import buat_pdf

        izin = self._izin(peruntukan_ruang="Kawasan Pertanian (P)", koordinat_disetujui="116.1, -8.1")
        izin.permohonan.data_teknis.peta_delineasi.save("peta.jpg", jpg())
        pdf = buat_pdf(izin)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreaterEqual(pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page "), 3)

    def test_tanpa_data_teknis_tetap_bisa_dicetak(self):
        from perizinan.dokumen_izin import buat_pdf

        p = self.disetujui()
        izin = IzinTerbit(permohonan=p, nomor_izin="X/1", tanggal_terbit=date(2026, 12, 9))
        self.assertTrue(buat_pdf(izin).startswith(b"%PDF"))
        self.assertEqual(dict(isi_dokumen(izin)["ketentuan"])["Koordinat Geografis yang disetujui"], "-")


class PratinjauDraf(DasarUji):
    def test_pemeriksa_bisa_melihat_draf_pemohon_tidak(self):
        p = self.disetujui()
        self.client.force_login(self.pimpinan)
        r = self.client.get(url("pratinjau_izin", p))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertFalse(IzinTerbit.objects.filter(permohonan=p).exists())
        self.client.force_login(self.pemohon.user)
        self.assertEqual(self.client.get(url("pratinjau_izin", p)).status_code, 404)

    def test_setelah_terbit_tidak_ada_draf(self):
        p = self.terbit()
        self.client.force_login(self.pimpinan)
        self.assertEqual(self.client.get(url("pratinjau_izin", p)).status_code, 404)

    def test_nilai_lewat_service_tanpa_data_tetap_jalan(self):
        p = self.dinilai()
        self.cek_instansi(p, self.penilai)
        services.nilai(p, self.penilai, HasilPenilaian.MEMENUHI, "Sesuai.", surat=surat())
        p.refresh_from_db()
        self.assertEqual(p.status, S.KAJIAN_PERTANAHAN)
        self.assertFalse(DataTeknis.objects.filter(permohonan=p).exists())
