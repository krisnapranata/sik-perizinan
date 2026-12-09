# Surat antar-instansi dan cek ulang dokumen

SIDE SMART saat ini berjalan **semi otomatis**: aplikasi menyiapkan draf surat, pejabat menandatangani
di luar aplikasi (basah + cap, atau aplikasi TTE lain), lalu surat bertanda tangan diunggah saat
dikirim. Pemohon tidak melihat surat-menyurat antar-instansi; ia hanya melihat status dan tahapan.

## Alur surat

| No | Dari | Ke | Surat | Kapan | Status sesudahnya |
| --- | --- | --- | --- | --- | --- |
| 1 | DPMPTSP | Dinas PUPR | Permohonan pemanfaatan ruang | Dokumen lengkap | Verifikasi tata ruang (PUPR) |
| 2 | Dinas PUPR | Kantah ATR/BPN | Permohonan PTP | Lokasi sesuai RTRW | Pertimbangan teknis pertanahan |
| 2a | Dinas PUPR | DPMPTSP | Balasan penolakan | Lokasi tidak sesuai RTRW | Menunggu keputusan Kepala Dinas |
| 3 | Kantah ATR/BPN | Dinas PUPR | Balasan PTP (persetujuan/penolakan) | PTP selesai | Balasan PUPR ke DPMPTSP |
| 4 | Dinas PUPR | DPMPTSP | Balasan persetujuan/penolakan | Setelah membaca balasan ATR/BPN | Menunggu validasi Kepala Dinas |

Kepala Dinas selalu yang memutuskan akhir: menerbitkan dengan TTE, atau menolak dengan alasan.

## Sudah dibaca

Setiap surat mencatat kapan dikirim dan **kapan dibaca**. Surat tercatat dibaca ketika pengguna
instansi penerima (atau petugas/Kepala Dinas untuk surat ke DPMPTSP) membuka halaman permohonan.
Pengirim membuka halaman yang sama tidak mengubah status baca. Status tampil di kartu
**Surat-menyurat**: "Dibaca … · waktu" atau "Belum dibaca".

## Cek ulang dokumen pemohon

Dinas PUPR dan Kantah ATR/BPN masing-masing wajib memeriksa ulang **setiap** dokumen pemohon, terpisah
dari pemeriksaan DPMPTSP. Setiap dokumen menampilkan lencana per pihak (DPMPTSP, PUPR, ATR/BPN).

- Hasil **Sesuai** atau penerusan ke tahap berikut hanya bisa disimpan bila semua dokumen sudah
  ditandai **Sesuai** oleh instansi itu.
- **Tidak sesuai** wajib diberi catatan. Instansi lalu memilih **Perlu perbaikan**: permohonan kembali
  ke pemohon, lalu ke DPMPTSP lagi setelah dikirim ulang.
- Bila pemohon mengganti berkas, hasil cek instansi untuk berkas itu dihapus sehingga wajib dicek ulang.

## Draf surat DPMPTSP ke Dinas PUPR

Tombol **Unduh draf surat** membuat PDF berwatermark DRAF mengikuti format surat permohonan
pemanfaatan ruang DPMPTSP: kop dinas, nomor/lampiran/perihal, "Yth. Ketua Forum Penataan Ruang
Cq. Kepala Dinas PUPR", isi yang merujuk surat pemohon (nama, selaku, nomor dan tanggal surat pemohon
dari formulir), tanda tangan Kepala Dinas (pengguna peran pimpinan yang aktif), tembusan Bupati, dan
lampiran data permohonan + daftar berkas.

Kop diatur lewat `.env`: `KOP_INSTANSI`, `KOP_DINAS`, `KOP_ALAMAT`, `KOP_KONTAK`, `KOP_LAMBANG`.

## Menuju otomatis penuh dengan TTE

Bagian yang sudah disiapkan:

- `MODE_SURAT` (`semi` sekarang, `otomatis` nanti) dan `TTE_PENYEDIA` di `.env`.
- `perizinan/surat.py`: pembuat surat terdaftar di `PEMBUAT_SURAT`, siap dipakai tanpa watermark.
- `perizinan/tte.py`: titik sambung penyedia TTE (`tandatangani(pdf, penanda, passphrase)`).
- Model `Surat.dibuat_sistem` untuk membedakan surat buatan sistem dari unggahan.

Langkah yang masih perlu dilakukan:

1. Kerja sama dan akses API TTE (BSrE/BSSN lewat esign-client Pemda), NIK penandatangan di setiap
   akun pejabat (DPMPTSP, PUPR, ATR/BPN).
2. Format surat PUPR ke ATR/BPN dan surat balasan (contoh resmi dari instansi masing-masing).
3. Mengisi `tte.tandatangani`, lalu pada mode otomatis tombol kirim membuat surat, meminta passphrase,
   menandatangani, dan menyimpan tanpa unggahan.
4. Kantah ATR/BPN biasanya menandatangani lewat sistemnya sendiri; balasan ATR/BPN kemungkinan tetap
   diunggah.
