# Surat Izin format PKKPR Nonberusaha

Untuk jenis izin **KKPR Nonberusaha**, SIDE SMART mencetak Surat Izin mengikuti format
Persetujuan Kesesuaian Kegiatan Pemanfaatan Ruang (PKKPR) untuk Kegiatan Nonberusaha yang dipakai
DPMPTSP Kabupaten Lombok Timur. Jenis izin lain tetap memakai dokumen satu halaman.

Dokumen dibuat otomatis saat Kepala Dinas menekan **Validasi dan tandatangani**. Isinya:

| Bagian | Isi |
| --- | --- |
| Halaman utama | Kop, judul, nomor, dasar hukum, data pemohon dan lokasi (butir 1–11), keputusan, ketentuan (butir 1–9), dengan mempertimbangkan, ketentuan lainnya, tanggal terbit, tanda tangan elektronik + QR, tembusan |
| Lampiran I | Pertimbangan, peta delineasi, sumber data peta, peraturan zonasi, keterangan lain (intensitas KDB/KLB/KDH, kewajiban PTP), tanda tangan |
| Lampiran II | Tabel koordinat geografis yang disetujui (hanya bila koordinat diisi) |

Setiap halaman memuat nomor izin, nomor halaman, dan alamat cek keaslian.

## Siapa mengisi apa

| Isian | Diisi oleh | Kapan | Wajib |
| --- | --- | --- | --- |
| Data pemohon (nama, NIK/NPWP, alamat, telepon, email) | Pemohon | Saat mendaftar akun | ya |
| Lokasi, luas dimohon, rencana kegiatan, titik koordinat | Pemohon | Formulir permohonan | sebagian |
| Bertindak atas nama, ketinggian min/maks, ada rencana teknis | Pemohon | Formulir permohonan | tidak |
| Jenis peruntukan pemanfaatan ruang | Dinas PUPR | Verifikasi tata ruang, hasil **Sesuai** | **ya** |
| KDB, KLB, KDH, GSB, jarak bebas, KTB, jaringan utilitas, indikasi program | Dinas PUPR | idem | tidak |
| Persyaratan pelaksanaan (satu butir per baris), uraian peraturan zonasi | Dinas PUPR | idem | tidak |
| Peta delineasi (gambar JPG) | Dinas PUPR | idem | tidak |
| Nomor PTP, tanggal PTP, luas tanah yang disetujui | Kantah ATR/BPN | Hasil PTP **dapat dipertimbangkan** | **ya** |
| Koordinat yang disetujui (satu titik per baris: `X, Y`) | Kantah ATR/BPN | idem | tidak |
| Keputusan (disetujui seluruhnya/sebagian) | Kepala Dinas | Validasi akhir | **ya** (bawaan: seluruhnya) |
| Nomor, tanggal, perihal pertimbangan Forum Penataan Ruang (FPR) | Kepala Dinas | Validasi akhir | tidak |

Isian yang kosong dicetak sebagai `-`. Nomor dan tanggal PTP otomatis masuk ke butir *Dengan
mempertimbangkan*, *Persyaratan pelaksanaan*, dan Lampiran I. Nomor FPR masuk ke *Dengan
mempertimbangkan* bila diisi.

Sebelum menandatangani, Kepala Dinas (juga petugas dan instansi teknis) bisa membuka **Pratinjau draf
izin** di halaman permohonan: PDF dengan watermark DRAF, tanpa nomor resmi dan tanpa tanda tangan.

## Teks tetap (Admin Sistem)

Di **Pengaturan sistem → Jenis izin → KKPR Nonberusaha**, bagian **Dokumen izin**:

- **Format dokumen**: `PKKPR Nonberusaha` atau `Umum`.
- **Format nomor izin**: bawaan `500.16.7.4/{urut}/PM/{bulan:02d}/{tahun}`. Kosongkan untuk memakai
  `FORMAT_NOMOR_IZIN` di `.env`.
- **Judul dokumen**, **paragraf pembuka / dasar hukum**, **dengan mempertimbangkan**, **ketentuan
  lainnya**, **jabatan penandatangan**, **tembusan**, **sumber data peta**: satu butir per baris.
  Bila peraturan berubah (mis. Perbup atau Keputusan Kadis baru), ubah di sini tanpa perlu mengubah
  kode.

Pangkat/golongan dan NIP penandatangan diambil dari akun Kepala Dinas (**Pengaturan sistem → Pengguna**,
kolom **NIP** dan **Pangkat / golongan**).

## Nomor urut melanjutkan buku agenda

Nomor urut dihitung per jenis izin per tahun. Agar bersambung dengan nomor manual (mis. terakhir
2381), buka **Pengaturan sistem → Penomoran izin**, tambah atau ubah baris *KKPR Nonberusaha* tahun
berjalan, isi **terakhir** = `2381`. Izin berikutnya bernomor `500.16.7.4/2382/PM/<bulan>/<tahun>`.

## Lambang di kop

Letakkan lambang Kabupaten Lombok Timur (PNG atau JPG, latar putih/transparan) di
`static/img/lambang-kabupaten.png`, atau arahkan `KOP_LAMBANG` di `.env` ke berkas lain. Tanpa berkas
itu, kop tercetak tanpa lambang.

## Untuk pengembang

- Pembuat PDF: `perizinan/dokumen_pkkpr.py` (`isi_dokumen()` menyusun isi sebagai data, `buat_pdf()`
  mencetaknya dengan ReportLab). Pemilih format: `perizinan/dokumen_izin.py:buat_pdf`.
- Data per permohonan: model `DataTeknis` (boleh diperbarui, berbeda dengan `PenilaianTeknis` yang
  tetap). Kolom per tahap dan isian wajib: `perizinan/forms.py` (`KOLOM_DATA`, `WAJIB_DATA`).
- Teks bawaan diisi migrasi `perizinan/migrations/0005_dokumen_pkkpr.py` (tidak menimpa isian admin).
- Uji: `perizinan/tests/test_dokumen_pkkpr.py`, dan E2E `e2e/test_alur_perizinan.py`.
