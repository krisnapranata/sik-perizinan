"""Skenario data demo: permohonan KKPR Nonberusaha rekaan yang mencakup SEMUA status alur.

Semua permohonan milik pemohon demo (pemohon@sik.test) sehingga `buat_akun_demo --reset/--hapus`
membersihkannya tanpa menyentuh data asli (lihat akun/demo.py). Setiap langkah dijalankan lewat
perizinan/services.py (bukan diisi langsung ke tabel), jadi riwayat, surat, cek dokumen, data teknis,
dan dokumen izin terbentuk persis seperti pemakaian sungguhan. Waktu setiap langkah lalu dimundurkan
agar tampak berjalan beberapa hari (termasuk satu permohonan yang melewati batas layanan).

Semua nama, nomor, dan koordinat adalah DATA REKAAN.
"""

import math
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import models
from django.utils import timezone

from akun import demo
from akun.models import Instansi, User
from basisdata.models import IzinNonOSS, Kecamatan
from perizinan import services
from perizinan.forms import FormulirForm
from perizinan.models import (
    Aksi,
    CekDokumenInstansi,
    Dokumen,
    HasilPenilaian as H,
    Keputusan,
    PenilaianTeknis,
    Permohonan,
    RiwayatVerifikasi,
    StatusCek,
    Surat,
    nomor_registrasi_baru,
)
from perizinan.surat import draf_permohonan_pupr, surat_umum

KETERANGAN = "Data contoh untuk demo aplikasi (rekaan)"
TANDA = "CONTOH"  # tanda air di setiap surat demo: data demo boleh ada di server production
KOP_PUPR = {"instansi": settings.KOP_INSTANSI, "dinas": "DINAS PEKERJAAN UMUM DAN PENATAAN RUANG",
            "alamat": [KETERANGAN]}
KOP_ATR = {"instansi": "KEMENTERIAN AGRARIA DAN TATA RUANG/BADAN PERTANAHAN NASIONAL",
           "dinas": "KANTOR PERTANAHAN KABUPATEN LOMBOK TIMUR", "alamat": [KETERANGAN], "lambang": False}
KADIS_PUPR = SimpleNamespace(nama="Ir. Lalu Ahmad Fauzi, M.T.", pangkat="Pembina Utama Muda (IV/c)",
                             nip="19720815 199803 1 006")
KAKANTAH = SimpleNamespace(nama="Baiq Sri Wahyuni, S.SiT., M.H.", pangkat="Pembina (IV/a)",
                           nip="19800423 200212 2 003")
JABATAN_PUPR = ["Kepala Dinas Pekerjaan Umum", "dan Penataan Ruang", "Kabupaten Lombok Timur"]
JABATAN_ATR = ["Kepala Kantor Pertanahan", "Kabupaten Lombok Timur"]
ROMAWI = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]

# Kelurahan NYATA dengan kecamatan yang benar: penerbitan/penolakan mencatat ke Database NonOSS dan
# membuat kelurahan bila namanya belum ada di data induk server; baris itu tidak ikut --hapus, jadi
# hanya nama desa sungguhan yang boleh dipakai di sini.
LOKASI = {
    "Pancor": ("Selong", -8.6512, 116.5318),
    "Danger": ("Masbagik", -8.6064, 116.4621),
    "Masbagik Selatan": ("Masbagik", -8.6301, 116.4526),
    "Masbagik Utara": ("Masbagik", -8.6085, 116.4488),
    "Gereneng": ("Sakra Timur", -8.7004, 116.5052),
    "Aikmel": ("Aikmel", -8.5853, 116.5537),
    "Labuhan Lombok": ("Pringgabaya", -8.4972, 116.6801),
}

TATA_RUANG = {
    "permukiman": {
        "peruntukan_ruang": "Kawasan Permukiman Perkotaan (PK)", "kdb_maks": "60%", "klb_maks": "1,2",
        "kdh_min": "20%", "gsb_min": "4 meter dari as jalan lingkungan", "jarak_bebas_min": "2 meter",
        "ktb_min": "-", "jaringan_utilitas": "Jaringan listrik PLN, air bersih PDAM",
        "indikasi_program": "Pengembangan kawasan permukiman",
        "persyaratan_pelaksanaan": "Menyediakan sumur resapan air hujan\n"
                                   "Tidak menutup saluran drainase lingkungan\n"
                                   "Mengurus Persetujuan Bangunan Gedung (PBG) sebelum membangun",
        "peraturan_zonasi": "Kegiatan rumah tinggal diperbolehkan (I) pada zona perumahan kepadatan sedang.",
    },
    "fasilitas": {
        "peruntukan_ruang": "Kawasan Permukiman Perdesaan (PD)", "kdb_maks": "50%", "klb_maks": "1,0",
        "kdh_min": "30%", "gsb_min": "6 meter dari as jalan desa", "jarak_bebas_min": "3 meter",
        "ktb_min": "-", "jaringan_utilitas": "Jaringan listrik PLN, air bersih perpipaan desa",
        "indikasi_program": "Penyediaan fasilitas sosial dan umum perdesaan",
        "persyaratan_pelaksanaan": "Menyediakan lahan parkir di dalam persil\n"
                                   "Menyediakan sumur resapan dan tempat sampah terpilah\n"
                                   "Mengurus Persetujuan Bangunan Gedung (PBG) sebelum membangun",
        "peraturan_zonasi": "Fasilitas sosial dan umum diperbolehkan (I) pada zona permukiman perdesaan "
                            "dengan intensitas sesuai ketentuan di atas.",
    },
}

# Setiap skenario: data formulir lalu langkah-langkah sampai status yang diinginkan.
# Langkah = (jam maju dari langkah sebelumnya, nama metode, argumen).
SKENARIO = [
    {
        "judul": "Gedung serbaguna desa (terbit lengkap)", "hari_lalu": 12, "kelurahan": "Gereneng",
        "rencana": "Pembangunan gedung serbaguna desa untuk kegiatan sosial dan musyawarah warga",
        "alamat": "Dusun Gereneng Timur, samping lapangan desa", "luas": 600,
        "atas_nama": "Pemerintah Desa Gereneng", "selaku": "Kepala Seksi Pemerintahan Desa Gereneng",
        "surat_pemohon": "140/45/GRN/2026", "tinggi": ("4 meter", "9 meter"), "teknis": True,
        "langkah": [
            (0, "kirim", {}), (3, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (2, "cek_instansi", {"siapa": "pupr"}),
            (24, "pupr_sesuai", {"tata": "fasilitas", "peta": True,
                                 "rek": "Lokasi sesuai RTRW: zona permukiman perdesaan, fasilitas umum "
                                        "diperbolehkan."}),
            (18, "baca", {"siapa": "atr"}), (2, "cek_instansi", {"siapa": "atr"}),
            (48, "atr", {"hasil": H.MEMENUHI, "luas": 590,
                         "rek": "Tanah dikuasai Pemerintah Desa berdasarkan bukti yang sah; PTP dapat "
                                "dipertimbangkan dengan luas 590 m2."}),
            (6, "baca", {"siapa": "pupr"}),
            (20, "pupr_balasan", {"hasil": H.MEMENUHI,
                                  "rek": "Sesuai PTP, Dinas PUPR menyetujui pemanfaatan ruang."}),
            (3, "baca", {"siapa": "petugas"}),
            ("akhir", "kadis_terbit", {"keputusan": Keputusan.SEBAGIAN, "fpr": True}),
        ],
    },
    {
        "judul": "Rumah tinggal (terbit)", "hari_lalu": 9, "kelurahan": "Pancor",
        "rencana": "Rumah tinggal satu lantai", "alamat": "Lingkungan Pancor Barat, Gang Melati",
        "luas": 180, "koordinat_geser": (0.0021, -0.0012),
        "langkah": [
            (0, "kirim", {}), (2, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (5, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (20, "pupr_sesuai", {"tata": "permukiman", "peta": True,
                                 "rek": "Lokasi pada zona perumahan, sesuai RTRW."}),
            (4, "baca", {"siapa": "atr"}), (1, "cek_instansi", {"siapa": "atr"}),
            (30, "atr", {"hasil": H.MEMENUHI, "rek": "PTP dapat dipertimbangkan seluruhnya."}),
            (3, "baca", {"siapa": "pupr"}),
            (20, "pupr_balasan", {"hasil": H.MEMENUHI, "rek": "Disetujui sesuai PTP."}),
            (2, "baca", {"siapa": "pimpinan"}),
            ("akhir", "kadis_terbit", {"keputusan": Keputusan.SELURUHNYA}),
        ],
    },
    {
        "judul": "TPQ (menunggu validasi Kepala Dinas)", "hari_lalu": 8, "kelurahan": "Danger",
        "rencana": "Pembangunan Taman Pendidikan Al-Qur'an (TPQ)", "alamat": "Dusun Danger Daya",
        "luas": 300, "atas_nama": "Yayasan Nurul Huda Danger (rekaan)", "selaku": "Ketua Yayasan",
        "surat_pemohon": "012/YNH/XI/2026", "teknis": True,
        "langkah": [
            (0, "kirim", {}), (4, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (22, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (26, "pupr_sesuai", {"tata": "fasilitas", "peta": True, "rek": "Sesuai RTRW."}),
            (20, "baca", {"siapa": "atr"}), (2, "cek_instansi", {"siapa": "atr"}),
            (30, "atr", {"hasil": H.MEMENUHI, "rek": "PTP dapat dipertimbangkan."}),
            (5, "baca", {"siapa": "pupr"}),
            (18, "pupr_balasan", {"hasil": H.MEMENUHI, "rek": "Dinas PUPR menyetujui."}),
        ],
    },
    {
        "judul": "Rumah di sempadan pantai (balasan penolakan PUPR, Kadis memutuskan)", "hari_lalu": 6,
        "kelurahan": "Labuhan Lombok", "rencana": "Rumah tinggal dua lantai",
        "alamat": "Kampung Nelayan, dekat garis pantai", "luas": 220, "koordinat_geser": (0.0030, 0.0040),
        "langkah": [
            (0, "kirim", {}), (3, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (24, "pupr_tolak", {"rek": "Lokasi berada di sempadan pantai (kurang dari 100 m dari titik "
                                       "pasang tertinggi). Tidak sesuai RTRW."}),
        ],
    },
    {
        "judul": "Lumbung pangan desa (balasan ATR/BPN di PUPR, belum dibaca)", "hari_lalu": 6,
        "kelurahan": "Gereneng", "rencana": "Pembangunan lumbung pangan masyarakat desa",
        "alamat": "Dusun Gereneng Barat", "luas": 400, "atas_nama": "Pemerintah Desa Gereneng",
        "selaku": "Sekretaris Desa Gereneng", "surat_pemohon": "500/61/GRN/2026",
        "koordinat_geser": (-0.0040, 0.0025),
        "langkah": [
            (0, "kirim", {}), (2, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (18, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (22, "pupr_sesuai", {"tata": "fasilitas", "rek": "Sesuai RTRW."}),
            (16, "baca", {"siapa": "atr"}), (2, "cek_instansi", {"siapa": "atr"}),
            (26, "atr", {"hasil": H.MEMENUHI, "rek": "PTP dapat dipertimbangkan."}),
        ],
    },
    {
        "judul": "Masjid (di Kantah ATR/BPN, sebagian dokumen dicek)", "hari_lalu": 5, "kelurahan": "Aikmel",
        "rencana": "Pembangunan masjid jami' dusun", "alamat": "Dusun Aikmel Timur", "luas": 1200,
        "atas_nama": "Panitia Pembangunan Masjid (rekaan)", "selaku": "Ketua Panitia",
        "surat_pemohon": "07/PPM/2026", "tinggi": ("6 meter", "18 meter"), "teknis": True,
        "langkah": [
            (0, "kirim", {}), (5, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (2, "cek_instansi", {"siapa": "pupr"}),
            (24, "pupr_sesuai", {"tata": "fasilitas", "rek": "Sesuai RTRW."}),
            (20, "baca", {"siapa": "atr"}), (1, "cek_instansi", {"siapa": "atr", "jumlah": 2}),
        ],
    },
    {
        "judul": "Posyandu (di PUPR, surat sudah dibaca)", "hari_lalu": 4, "kelurahan": "Masbagik Selatan",
        "rencana": "Pembangunan gedung Posyandu dusun", "alamat": "Dusun Lendang Bedurik", "luas": 150,
        "atas_nama": "Pemerintah Desa Masbagik Selatan", "selaku": "Kepala Urusan Umum",
        "surat_pemohon": "440/22/MBS/2026",
        "langkah": [
            (0, "kirim", {}), (3, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr", "jumlah": 2}),
        ],
    },
    {
        "judul": "Rumah tinggal (surat ke PUPR belum dibaca, lewat batas layanan)", "hari_lalu": 17,
        "kelurahan": "Masbagik Utara", "rencana": "Rumah tinggal dan kios kecil di halaman",
        "alamat": "Dusun Kumbang", "luas": 250,
        "langkah": [(0, "kirim", {}), (20, "cek_dpmptsp", {}), (1, "teruskan", {})],
    },
    {
        "judul": "Rumah tinggal (diajukan, sedang diperiksa DPMPTSP)", "hari_lalu": 1, "kelurahan": "Pancor",
        "rencana": "Rumah tinggal satu lantai", "alamat": "Lingkungan Pancor Timur", "luas": 200,
        "koordinat_geser": (-0.0015, 0.0020),
        "langkah": [(0, "kirim", {}), (3, "cek_dpmptsp", {"jumlah": 2})],
    },
    {
        "judul": "Sekretariat karang taruna (baru diajukan)", "hari_lalu": 1, "kelurahan": "Labuhan Lombok",
        "rencana": "Pembangunan sekretariat karang taruna", "alamat": "Lingkungan Pelabuhan", "luas": 120,
        "atas_nama": "Karang Taruna Labuhan Lombok (rekaan)", "selaku": "Ketua Karang Taruna",
        "surat_pemohon": "03/KT-LL/XII/2026", "koordinat_geser": (-0.0050, -0.0030),
        "langkah": [(5, "kirim", {})],
    },
    {
        "judul": "Rumah tinggal (DPMPTSP minta perbaikan)", "hari_lalu": 3, "kelurahan": "Aikmel",
        "rencana": "Rumah tinggal", "alamat": "Dusun Aikmel Barat", "luas": 160,
        "koordinat_geser": (0.0022, -0.0031),
        "langkah": [
            (0, "kirim", {}),
            (4, "cek_dpmptsp", {"tidak_sesuai": {"KTP pemohon": "Foto KTP buram, NIK tidak terbaca."}}),
            (0, "minta_perbaikan", {"catatan": "Unggah ulang KTP pemohon yang jelas terbaca."}),
        ],
    },
    {
        "judul": "Rumah tinggal (PUPR minta revisi lokasi)", "hari_lalu": 7, "kelurahan": "Danger",
        "rencana": "Rumah tinggal dan kandang ternak kecil", "alamat": "Dusun Danger Lauk, tepi sungai",
        "luas": 350, "koordinat_geser": (0.0035, 0.0010),
        "langkah": [
            (0, "kirim", {}), (3, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (22, "pupr_revisi", {"rek": "Sebagian bidang masuk sempadan sungai. Geser rencana bangunan "
                                        "minimal 15 m dari tepi sungai dan perbarui titik koordinat."}),
        ],
    },
    {
        "judul": "Rumah tinggal (ATR/BPN kembalikan: bukti tanah tidak terbaca)", "hari_lalu": 9,
        "kelurahan": "Masbagik Utara", "rencana": "Rumah tinggal dua lantai", "alamat": "Dusun Paok Lombok",
        "luas": 275, "koordinat_geser": (-0.0020, 0.0030),
        "langkah": [
            (0, "kirim", {}), (2, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (18, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (24, "pupr_sesuai", {"tata": "permukiman", "rek": "Sesuai RTRW."}),
            (20, "baca", {"siapa": "atr"}),
            (2, "cek_instansi", {"siapa": "atr", "tidak_sesuai": {
                "Bukti penguasaan tanah": "Pindaian sertifikat terpotong, nomor hak dan luas tidak terbaca."}}),
            (1, "atr_revisi", {"rek": "Unggah ulang bukti penguasaan tanah (sertifikat) lengkap semua halaman."}),
        ],
    },
    {
        "judul": "Rumah tinggal (ditolak DPMPTSP)", "hari_lalu": 11, "kelurahan": "Masbagik Selatan",
        "rencana": "Rumah tinggal", "alamat": "Dusun Lendang Nangka", "luas": 210,
        "koordinat_geser": (0.0018, 0.0026),
        "langkah": [
            (0, "kirim", {}),
            (5, "cek_dpmptsp", {"tidak_sesuai": {
                "Bukti penguasaan tanah": "Bukti penguasaan atas nama pihak lain tanpa surat kuasa."}}),
            (1, "tolak_dpmptsp", {"catatan": "Bukti penguasaan tanah atas nama pihak lain tanpa surat kuasa. "
                                             "Silakan ajukan permohonan baru oleh pemilik tanah."}),
        ],
    },
    {
        "judul": "Gudang alat nelayan (PTP menolak, ditolak Kepala Dinas)", "hari_lalu": 14,
        "kelurahan": "Labuhan Lombok", "rencana": "Gudang penyimpanan alat tangkap kelompok nelayan",
        "alamat": "Lingkungan Ketapang", "luas": 320, "atas_nama": "Kelompok Nelayan Bahari (rekaan)",
        "selaku": "Ketua Kelompok", "surat_pemohon": "05/KNB/X/2026", "koordinat_geser": (0.0012, -0.0045),
        "langkah": [
            (0, "kirim", {}), (3, "cek_dpmptsp", {}), (1, "teruskan", {}),
            (20, "baca", {"siapa": "pupr"}), (1, "cek_instansi", {"siapa": "pupr"}),
            (24, "pupr_sesuai", {"tata": "fasilitas", "rek": "Sesuai RTRW."}),
            (20, "baca", {"siapa": "atr"}), (1, "cek_instansi", {"siapa": "atr"}),
            (40, "atr", {"hasil": H.TIDAK_MEMENUHI,
                         "rek": "Bidang tanah tercatat dalam perkara sengketa kepemilikan. PTP tidak dapat "
                                "dipertimbangkan sampai ada putusan berkekuatan hukum tetap."}),
            (5, "baca", {"siapa": "pupr"}),
            (20, "pupr_balasan", {"hasil": H.TIDAK_MEMENUHI, "rek": "Menolak sesuai hasil PTP."}),
            (4, "baca", {"siapa": "pimpinan"}),
            (20, "kadis_tolak", {"catatan": "Hasil PTP Kantah ATR/BPN tidak mendukung: tanah dalam sengketa."}),
        ],
    },
    {
        "judul": "Rumah tinggal (masih draf)", "hari_lalu": 2, "kelurahan": "Pancor",
        "rencana": "Rumah tinggal", "alamat": "Lingkungan Pancor Utara", "luas": 140,
        "koordinat_geser": (0.0040, 0.0010), "unggah": 2, "langkah": [],
    },
]


def _pdf_contoh(judul, baris):
    """PDF satu halaman berlabel CONTOH, pengganti berkas pindaian pemohon."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    keluaran = BytesIO()
    c = canvas.Canvas(keluaran, pagesize=A4)
    c.setTitle(judul)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(60, 780, judul)
    c.setFont("Helvetica", 11)
    for i, teks in enumerate(baris):
        c.drawString(60, 750 - 18 * i, teks)
    c.saveState()
    c.setFont("Helvetica-Bold", 44)
    c.setFillGray(0.85)
    c.translate(A4[0] / 2, A4[1] / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "CONTOH - DATA REKAAN")
    c.restoreState()
    c.showPage()
    c.save()
    return keluaran.getvalue()


def _peta_jpg(titik, judul):
    """Peta delineasi sederhana (JPG) dari titik (bujur, lintang)."""
    from PIL import Image, ImageDraw

    lebar, tinggi, tepi = 900, 600, 140
    gambar = Image.new("RGB", (lebar, tinggi), (234, 241, 226))
    gores = ImageDraw.Draw(gambar)
    for x in range(0, lebar, 60):
        gores.line([(x, 0), (x, tinggi)], fill=(214, 224, 206))
    for y in range(0, tinggi, 60):
        gores.line([(0, y), (lebar, y)], fill=(214, 224, 206))
    xs, ys = [t[0] for t in titik], [t[1] for t in titik]
    rentang = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    skala = min(lebar, tinggi) - 2 * tepi

    def piksel(x, y):
        return (lebar / 2 + (x - (max(xs) + min(xs)) / 2) / rentang * skala,
                tinggi / 2 - (y - (max(ys) + min(ys)) / 2) / rentang * skala)

    sudut = [piksel(x, y) for x, y in titik]
    gores.polygon(sudut, fill=(250, 214, 120), outline=(190, 40, 40), width=4)
    for i, (x, y) in enumerate(sudut, 1):
        gores.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(190, 40, 40))
        gores.text((x + 9, y - 16), f"P{i}", fill=(40, 40, 40))
    gores.text((20, 18), judul, fill=(30, 30, 30))
    gores.text((20, tinggi - 30), "Peta delineasi - data rekaan untuk demo", fill=(90, 90, 90))
    gores.polygon([(lebar - 50, 30), (lebar - 60, 60), (lebar - 40, 60)], fill=(30, 30, 30))
    gores.text((lebar - 54, 64), "U", fill=(30, 30, 30))
    keluaran = BytesIO()
    gambar.save(keluaran, "JPEG", quality=88)
    return keluaran.getvalue()


def _sudut_bidang(lintang, bujur, luas):
    """Empat titik (bujur, lintang) bidang kira-kira persegi panjang seluas `luas` m2."""
    panjang, lebar = math.sqrt(luas * 1.5), math.sqrt(luas / 1.5)
    dy, dx = lebar / 2 / 111_320, panjang / 2 / (111_320 * math.cos(math.radians(lintang)))
    return [(bujur - dx, lintang + dy), (bujur + dx, lintang + dy),
            (bujur + dx, lintang - dy), (bujur - dx, lintang - dy)]


class _Penomoran:
    def __init__(self):
        self.dpmptsp, self.pupr, self.atr, self.fpr = 331, 214, 102, 41

    def ambil(self, jenis):
        setattr(self, jenis, getattr(self, jenis) + 1)
        return getattr(self, jenis)


class _Skenario:
    """Menjalankan satu skenario; setiap langkah lewat services, lalu waktunya dimundurkan."""

    def __init__(self, data, pemohon, akun, mulai, nomor):
        self.d, self.pemohon, self.akun, self.mulai, self.nomor = data, pemohon, akun, mulai, nomor
        awal = timezone.localtime(mulai - timedelta(days=data["hari_lalu"]))
        self.waktu = self._hari_kerja(awal.replace(hour=8, minute=20, second=0, microsecond=0))
        kec, lintang, bujur = LOKASI[data["kelurahan"]]
        geser = data.get("koordinat_geser", (0, 0))
        self.kecamatan = Kecamatan.objects.get(nama=kec)
        self.lintang, self.bujur = lintang + geser[0], bujur + geser[1]

    # ---------- waktu ----------

    def _maju(self, jam):
        if jam == "akhir":  # langkah terakhir: hari ini, setengah jam lalu
            self.waktu = max(self.waktu, self.mulai - timedelta(minutes=30))
            return
        self.waktu += timedelta(hours=jam)
        lokal = timezone.localtime(self.waktu)
        if lokal.hour >= 16 or lokal.hour < 8:  # di luar jam kerja: pindah ke pagi hari kerja berikutnya
            pagi = lokal + timedelta(days=1) if lokal.hour >= 16 else lokal
            self.waktu = pagi.replace(hour=8, minute=lokal.minute % 50 + 5)
        self.waktu = self._hari_kerja(self.waktu)

    @staticmethod
    def _hari_kerja(waktu):
        """Sabtu/Minggu digeser ke Senin pagi."""
        lokal = timezone.localtime(waktu)
        if lokal.weekday() < 5:
            return waktu
        return (lokal + timedelta(days=7 - lokal.weekday())).replace(hour=8, minute=lokal.minute % 50 + 5)

    def _mundurkan(self):
        """Semua baris milik permohonan ini yang dibuat pada langkah barusan diberi waktu simulasi."""
        t = min(self.waktu, self.mulai - timedelta(minutes=5))
        p, m = self.p, self.mulai
        Permohonan.objects.filter(pk=p.pk, dibuat_pada__gte=m).update(dibuat_pada=t)
        Permohonan.objects.filter(pk=p.pk, diajukan_pada__gte=m).update(diajukan_pada=t)
        Dokumen.objects.filter(permohonan=p, diunggah_pada__gte=m).update(diunggah_pada=t)
        CekDokumenInstansi.objects.filter(dokumen__permohonan=p, waktu__gte=m).update(waktu=t)
        Surat.objects.filter(permohonan=p, dikirim_pada__gte=m).update(dikirim_pada=t)
        Surat.objects.filter(permohonan=p, dibaca_pada__gte=m).update(dibaca_pada=t)
        # Riwayat dan penilaian adalah catatan tetap; pengecualian HANYA untuk permohonan demo.
        assert demo.adalah_permohonan_demo(p)
        models.QuerySet.update(RiwayatVerifikasi.objects.filter(permohonan=p, waktu__gte=m), waktu=t)
        models.QuerySet.update(PenilaianTeknis.objects.filter(permohonan=p, waktu__gte=m), waktu=t)
        p.refresh_from_db()

    def _tanggal(self):
        return timezone.localtime(min(self.waktu, self.mulai)).date()

    # ---------- jalankan ----------

    def jalankan(self):
        self._isi()
        self._mundurkan()
        for jam, metode, argumen in self.d["langkah"]:
            self._maju(jam)
            getattr(self, metode)(**argumen)
            self._mundurkan()
        if self.p.diajukan_pada:
            IzinNonOSS.objects.filter(permohonan=self.p).update(
                tanggal_permohonan=timezone.localtime(self.p.diajukan_pada).date())
        return self.p

    def _isi(self):
        d, user = self.d, self.pemohon.user
        p = services.buat_permohonan(self.pemohon, self.akun["jenis"], user)
        Permohonan.objects.filter(pk=p.pk).update(nomor_registrasi=nomor_registrasi_baru(self.waktu.date()))
        p.refresh_from_db()
        isian = {
            "lokasi_alamat": d["alamat"], "kecamatan": self.kecamatan.pk, "kelurahan_nama": d["kelurahan"],
            "luas_tanah": str(d["luas"]), "rencana_kegiatan": d["rencana"],
            "koordinat": f"{self.lintang:.6f}, {self.bujur:.6f}",
            "bertindak_atas_nama": d.get("atas_nama", ""), "selaku": d.get("selaku", ""),
            "nomor_surat_pemohon": d.get("surat_pemohon", ""),
            "tanggal_surat_pemohon": (self.waktu.date() - timedelta(days=2)).isoformat()
            if d.get("surat_pemohon") else "",
            "ketinggian_min": d.get("tinggi", ("", ""))[0], "ketinggian_maks": d.get("tinggi", ("", ""))[1],
            "ada_rencana_teknis": "on" if d.get("teknis") else "",
        }
        form = FormulirForm(isian, instance=p)
        if not form.is_valid():
            raise ValueError(f"Formulir skenario '{d['judul']}' tidak valid: {form.errors.as_text()}")
        services.simpan_formulir(p, form, user)
        syarat = list(p.syarat_berlaku())
        for s in syarat[: d.get("unggah", len(syarat))]:
            berkas = _pdf_contoh(s.nama, [
                f"Pemohon: {self.pemohon.nama}", f"Permohonan: {p.nomor_registrasi}",
                f"Lokasi: {d['alamat']}, {d['kelurahan']}", KETERANGAN,
            ])
            services.unggah_dokumen(p, s, ContentFile(berkas, name=f"{s.nama}.pdf"), user)
        self.p = p

    # ---------- langkah ----------

    def kirim(self):
        services.kirim(self.p, self.pemohon.user)

    def cek_dpmptsp(self, jumlah=None, tidak_sesuai=None):
        tidak_sesuai = tidak_sesuai or {}
        for dok in list(self.p.dokumen.select_related("syarat"))[:jumlah]:
            catatan = tidak_sesuai.get(dok.syarat.nama, "")
            services.cek_dokumen(dok, StatusCek.TIDAK_SESUAI if catatan else StatusCek.SESUAI,
                                 self.akun["petugas"], catatan)

    def minta_perbaikan(self, catatan):
        services.proses(self.p, Aksi.MINTA_PERBAIKAN, self.akun["petugas"], catatan)

    def tolak_dpmptsp(self, catatan):
        services.proses(self.p, Aksi.TOLAK, self.akun["petugas"], catatan)

    def teruskan(self):
        tanggal, n = self._tanggal(), self.nomor.ambil("dpmptsp")
        nomor = f"500.16.7.4/{n}/PM/{tanggal.month:02d}/{tanggal.year}"
        # Ditandatangani akun Kepala Dinas DEMO (bukan pimpinan aktif pertama, yang di production
        # adalah Kepala Dinas sungguhan) dan bertanda air CONTOH.
        pdf = draf_permohonan_pupr(self.p, self.akun["pupr_instansi"], nomor, tanggal, draf=False,
                                   penanda=self.akun["pimpinan"], tanda=TANDA)
        services.proses(self.p, Aksi.TERUSKAN, self.akun["petugas"], surat=self._surat(nomor, pdf))

    def baca(self, siapa):
        services.tandai_dibaca(self.p, self.akun[siapa])

    def cek_instansi(self, siapa, jumlah=None, tidak_sesuai=None):
        tidak_sesuai = tidak_sesuai or {}
        for dok in list(self.p.dokumen.select_related("syarat"))[:jumlah]:
            catatan = tidak_sesuai.get(dok.syarat.nama, "")
            services.cek_dokumen_instansi(dok, StatusCek.TIDAK_SESUAI if catatan else StatusCek.SESUAI,
                                          self.akun[siapa], catatan)

    def pupr_sesuai(self, tata, rek, peta=False):
        data = dict(TATA_RUANG[tata])
        if peta:
            titik = _sudut_bidang(self.lintang, self.bujur, float(self.p.luas_tanah))
            data["peta_delineasi"] = ContentFile(_peta_jpg(titik, f"{self.d['rencana']} - "
                                                                  f"{self.d['kelurahan']}"), name="peta.jpg")
        tanggal, n = self._tanggal(), self.nomor.ambil("pupr")
        nomor = f"600.2/{n}/PUPR-TR/{tanggal.year}"
        pdf = surat_umum(
            KOP_PUPR, nomor, tanggal, "Permohonan Pertimbangan Teknis Pertanahan",
            ["Kepala Kantor Pertanahan", "Kabupaten Lombok Timur"],
            [f"Menindaklanjuti surat Kepala DPMPTSP Kabupaten Lombok Timur perihal permohonan pemanfaatan "
             f"ruang atas nama {self._pemohon_teks()} (nomor registrasi {self.p.nomor_registrasi}), Dinas "
             f"PUPR telah melakukan verifikasi dan lokasi dinyatakan sesuai dengan Rencana Tata Ruang "
             f"Wilayah dengan peruntukan {data['peruntukan_ruang']}.",
             "Sehubungan dengan hal tersebut, mohon Pertimbangan Teknis Pertanahan atas bidang tanah di "
             f"{self.d['alamat']}, {self.d['kelurahan']}, seluas {float(self.p.luas_tanah):g} m2.",
             "Demikian disampaikan, atas perhatian dan kerja samanya diucapkan terima kasih."],
            JABATAN_PUPR, KADIS_PUPR, ["Kepala DPMPTSP Kabupaten Lombok Timur"], lampiran="1 (satu) berkas",
            draf=TANDA,
        )
        services.nilai(self.p, self.akun["pupr"], H.MEMENUHI, rek, data_teknis=data,
                       surat=self._surat(nomor, pdf, "Permohonan Pertimbangan Teknis Pertanahan"))

    def pupr_revisi(self, rek):
        services.nilai(self.p, self.akun["pupr"], H.REVISI, rek)

    def pupr_tolak(self, rek):
        self._balasan_pupr(H.TIDAK_MEMENUHI, rek)

    def pupr_balasan(self, hasil, rek):
        self._balasan_pupr(hasil, rek)

    def _balasan_pupr(self, hasil, rek):
        tanggal, n = self._tanggal(), self.nomor.ambil("pupr")
        nomor = f"600.2/{n}/PUPR-TR/{tanggal.year}"
        setuju = hasil == H.MEMENUHI
        perihal = f"{'Persetujuan' if setuju else 'Penolakan'} Pemanfaatan Ruang"
        pdf = surat_umum(
            KOP_PUPR, nomor, tanggal, perihal,
            ["Kepala Dinas Penanaman Modal dan PTSP", "Kabupaten Lombok Timur"],
            [f"Menindaklanjuti surat Saudara perihal permohonan pemanfaatan ruang atas nama "
             f"{self._pemohon_teks()} (nomor registrasi {self.p.nomor_registrasi}), dengan ini disampaikan "
             f"bahwa Dinas PUPR {'MENYETUJUI' if setuju else 'TIDAK MENYETUJUI'} pemanfaatan ruang dimaksud.",
             f"Pertimbangan: {rek}",
             "Demikian disampaikan untuk dipergunakan sebagaimana mestinya."],
            JABATAN_PUPR, KADIS_PUPR, draf=TANDA,
        )
        services.nilai(self.p, self.akun["pupr"], hasil, rek, surat=self._surat(nomor, pdf, perihal))

    def atr(self, hasil, rek, luas=None):
        tanggal, n = self._tanggal(), self.nomor.ambil("atr")
        nomor = f"MP.01.02/{n}-52.03/{ROMAWI[tanggal.month]}/{tanggal.year}"
        setuju = hasil == H.MEMENUHI
        data = None
        if setuju:
            luas = luas or float(self.p.luas_tanah)
            titik = _sudut_bidang(self.lintang, self.bujur, luas)
            data = {"nomor_ptp": f"{n}/PTP-52.03/{tanggal.year}", "tanggal_ptp": tanggal,
                    "luas_disetujui": luas,
                    "koordinat_disetujui": "\n".join(f"{x:.10f}, {y:.10f}" for x, y in titik)}
        perihal = "Pertimbangan Teknis Pertanahan"
        pdf = surat_umum(
            KOP_ATR, nomor, tanggal, perihal,
            ["Kepala Dinas Pekerjaan Umum dan Penataan Ruang", "Kabupaten Lombok Timur"],
            [f"Menindaklanjuti surat Saudara perihal Permohonan Pertimbangan Teknis Pertanahan atas nama "
             f"{self._pemohon_teks()} (nomor registrasi {self.p.nomor_registrasi}), Kantor Pertanahan telah "
             "melakukan penelitian data fisik dan yuridis bidang tanah dimaksud.",
             f"Hasil: {rek}"
             + (f" Nomor PTP {data['nomor_ptp']}, luas yang dapat dipertimbangkan {luas:g} m2." if data else ""),
             "Demikian disampaikan untuk dipergunakan sebagaimana mestinya."],
            JABATAN_ATR, KAKANTAH, draf=TANDA,
        )
        services.nilai(self.p, self.akun["atr"], hasil, rek, data_teknis=data,
                       surat=self._surat(nomor, pdf, perihal))

    def atr_revisi(self, rek):
        services.nilai(self.p, self.akun["atr"], H.REVISI, rek)

    def kadis_terbit(self, keputusan, fpr=False):
        data = {"keputusan": keputusan}
        if fpr:
            tanggal = self._tanggal() - timedelta(days=1)
            data.update(nomor_fpr=f"650/{self.nomor.ambil('fpr')}/FPR/{tanggal.year}", tanggal_fpr=tanggal,
                        perihal_fpr="Rekomendasi Forum Penataan Ruang Kabupaten Lombok Timur")
        services.terbitkan(self.p, self.akun["pimpinan"], data_akhir=data)

    def kadis_tolak(self, catatan):
        services.proses(self.p, Aksi.TOLAK, self.akun["pimpinan"], catatan)

    # ---------- bantuan ----------

    def _pemohon_teks(self):
        teks = self.pemohon.nama
        if self.p.bertindak_atas_nama:
            teks += f" untuk {self.p.bertindak_atas_nama}"
        return teks

    def _surat(self, nomor, pdf, perihal=""):
        return {"nomor": nomor, "tanggal": self._tanggal(), "perihal": perihal,
                "berkas": ContentFile(pdf, name="surat.pdf")}


def buat(pemohon, jenis):
    """Jalankan semua skenario untuk pemohon demo. Panggil di dalam notifikasi.senyap() + atomic."""
    if pemohon.user.email != demo.EMAIL_PEMOHON_DEMO:
        raise ValueError("Skenario demo hanya untuk pemohon demo.")
    akun = {
        "petugas": User.objects.get(email="petugas@sik.test"),
        "pupr": User.objects.get(email="pupr@sik.test"),
        "atr": User.objects.get(email="atrbpn@sik.test"),
        "pimpinan": User.objects.get(email="pimpinan@sik.test"),
        "jenis": jenis,
    }
    akun["pupr_instansi"] = jenis.instansi or Instansi.objects.get(pk=akun["pupr"].instansi_id)
    mulai, nomor = timezone.now(), _Penomoran()
    # Urut dari yang paling lama agar nomor surat berurutan menurut tanggal.
    urutan = sorted(SKENARIO, key=lambda d: -d["hari_lalu"])
    return [_Skenario(d, pemohon, akun, mulai, nomor).jalankan() for d in urutan]
