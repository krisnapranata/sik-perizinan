# Panduan akun demo

Akun demo dipakai untuk mencoba atau mempresentasikan alur perizinan dari pengajuan sampai izin terbit,
tanpa menyentuh data asli. Alurnya mengikuti [`alur-proses-perizinan.md`](../alur-proses-perizinan.md).

## Daftar akun

Login memakai **email** di halaman **Masuk** (`/akun/masuk/`).

| Email | Password (komputer pengembang) | Peran | Nama demo | Tugas dalam alur |
| --- | --- | --- | --- | --- |
| `pemohon@sik.test` | `demo123` | Pemohon | Baiq Rinjani | Mengajukan izin, mengunggah syarat, memperbaiki atau merevisi lokasi, mengunduh izin |
| `petugas@sik.test` | `demo123` | Petugas DPMPTSP | Baiq Nurul Aini | Verifikasi kelengkapan administrasi; mengembalikan ke pemohon atau meneruskan ke Dinas PUPR |
| `pupr@sik.test` | `demo123` | Instansi Teknis: Dinas PUPR | Lalu Ahmad Fauzi | Verifikasi kesesuaian tata ruang (RTRW); meminta PTP ke Kantah ATR/BPN, meminta revisi lokasi, atau menolak |
| `atrbpn@sik.test` | `demo123` | Instansi Teknis: Kantah ATR/BPN | Baiq Sri Wahyuni | Memproses Pertimbangan Teknis Pertanahan (PTP) dan menyampaikan hasilnya ke DPMPTSP |
| `pimpinan@sik.test` | `demo123` | Pimpinan / Kepala Dinas | H. Muhammad Zaini | Validasi akhir dan tanda tangan elektronik (TTE), atau menolak; melihat laporan |
| `admin@sik.test` | `demo123` | Admin Sistem | Admin Sistem | Pengaturan sistem: akun, jenis izin, syarat, instansi, template email |

Di **server production** password `demo123` ditolak. Password semua akun demo ditentukan sendiri saat
menjalankan perintah `buat_akun_demo` (lihat [Menyiapkan data demo](#menyiapkan-data-demo)).

Yang dilihat tiap akun:

- **Pemohon** hanya melihat permohonannya sendiri.
- **Petugas** melihat semua permohonan yang sudah diajukan. **Antrean saya** berisi permohonan berstatus
  *Diajukan*.
- **Dinas PUPR** dan **Kantah ATR/BPN** hanya melihat permohonan yang pernah diteruskan ke instansinya.
  Antreannya berisi permohonan yang sedang menunggu kajian mereka.
- **Kepala Dinas** melihat permohonan yang menunggu validasi akhir dan yang pernah ia putuskan.
- **Admin Sistem** tidak melihat data rinci permohonan; hanya pengaturan dan angka agregat.

## Mencoba alur lengkap

Data demo berisi satu permohonan KKPR Nonberusaha milik `pemohon@sik.test` yang sudah **Diajukan**.
Untuk berganti akun, klik ikon keluar di pojok kiri bawah sidebar. Supaya lebih cepat, pakai dua
jendela browser (biasa dan penyamaran/incognito).

1. **Pemohon** (`pemohon@sik.test`): buka **Dashboard** atau **Permohonan saya** untuk melihat
   permohonan contoh dan posisi alurnya.
2. **Petugas DPMPTSP** (`petugas@sik.test`): buka **Antrean saya**, pilih permohonan, tandai setiap
   dokumen **Sesuai**, lalu klik **Lengkap, teruskan ke Dinas PUPR**.
3. **Dinas PUPR** (`pupr@sik.test`): buka permohonan dari **Antrean saya**, pilih
   **Sesuai tata ruang (RTRW)**. Kantah ATR/BPN tujuan sudah terisi. Tulis hasil kajian, boleh
   melampirkan surat permohonan PTP, lalu klik **Simpan penilaian**.
4. **Kantah ATR/BPN** (`atrbpn@sik.test`): buka permohonan dari **Antrean saya**, pilih hasil PTP,
   tulis hasil kajian, lalu klik **Sampaikan hasil PTP**.
5. **Kepala Dinas** (`pimpinan@sik.test`): buka permohonan dari **Antrean saya**, periksa kajian
   teknis, centang pernyataan, lalu klik **Validasi dan tandatangani**. Nomor izin dibuat otomatis.
6. **Pemohon**: status menjadi **Terbit**. Klik **Lihat dokumen izin** atau **Unduh izin**. Dokumen
   memuat nama Kepala Dinas dan kode QR; pindai QR untuk membuka halaman cek keaslian.

Izin dari data demo bernomor `DEMO-...`, sehingga tidak memakai urutan nomor izin resmi.

### Mencoba cabang lain

| Cabang | Caranya |
| --- | --- |
| Berkas tidak lengkap | Langkah 2: tandai dokumen **Tidak sesuai** dengan catatan, tulis catatan, klik **Minta perbaikan**. Pemohon mengunggah ulang lalu **Kirim permohonan** lagi. |
| Revisi rencana lokasi | Langkah 3: pilih **Perlu revisi rencana lokasi**. Pemohon mengubah formulir lokasi, **Simpan formulir**, lalu **Kirim permohonan**. Permohonan kembali ke petugas. |
| Ditolak Dinas PUPR | Langkah 3: pilih **Tidak sesuai tata ruang**. Permohonan ditolak dengan alasan yang ditulis. |
| Ditolak Kepala Dinas | Langkah 4: pilih **PTP: tidak dapat dipertimbangkan**. Di langkah 5, Kepala Dinas melihat peringatan, mengisi **Alasan penolakan**, lalu **Tolak permohonan**. |

Status permohonan juga bisa dicek tanpa login di menu **Cek status** (`/cek-status/`) dengan nomor
registrasi. Halaman itu tidak menampilkan nama petugas.

## Menyiapkan data demo

| Keperluan | Komputer pengembang | Server (Docker) |
| --- | --- | --- |
| Buat akun dan data demo | `python manage.py buat_akun_demo` | `docker compose exec web python manage.py buat_akun_demo` |
| Kembali ke keadaan awal (permohonan contoh kembali *Diajukan*) | `python manage.py buat_akun_demo --reset` | `docker compose exec web python manage.py buat_akun_demo --reset` |
| Buang data demo dan nonaktifkan akun | `python manage.py buat_akun_demo --hapus` | `docker compose exec web python manage.py buat_akun_demo --hapus` |

- Ketiganya hanya menyentuh data demo (permohonan milik `pemohon@sik.test` dan contoh investasi
  bertanda "(contoh)"). Data asli tidak disentuh.
- Akun demo tidak pernah dihapus, karena log audit merujuk ke akun itu. `--hapus` hanya
  menonaktifkannya; `--reset` mengaktifkannya kembali.
- Menjalankan `buat_akun_demo` lagi aman: akun yang belum ada (mis. `atrbpn@sik.test` setelah
  pembaruan) dibuat, akun yang sudah ada hanya disetel ulang password-nya.
- Jalankan `--hapus` sebelum go-live.

## Bila ada masalah

- **Antrean kosong**: pastikan permohonan sudah sampai di tahap peran itu. Permohonan contoh mulai
  dari petugas. Kalau sudah terbit saat latihan, jalankan `--reset`.
- **Akun ATR/BPN tidak bisa login**: jalankan `buat_akun_demo` sekali lagi setelah `migrate`.
- **Tombol Validasi dan tandatangani tidak muncul**: tombol hanya tampil untuk Kepala Dinas dan hanya
  setelah Kantah ATR/BPN menyampaikan hasil PTP.
- **Email notifikasi tidak masuk**: selama `EMAIL_HOST` kosong, email hanya tercetak di terminal
  `runserver`. Lihat [PANDUAN_EMAIL.md](PANDUAN_EMAIL.md).
