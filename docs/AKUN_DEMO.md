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

Data demo berisi 16 permohonan KKPR Nonberusaha milik `pemohon@sik.test` yang mencakup **semua
status** alur. Semuanya dijalankan lewat alur aplikasi (bukan diisi langsung ke database), jadi riwayat,
surat antar-instansi (PDF), tanda sudah dibaca, cek dokumen per instansi, data teknis, dan Surat Izin
PKKPR terbentuk seperti pemakaian sungguhan. Waktunya tersebar 17 hari ke belakang pada jam kerja.
Semua nama, nomor surat, dan koordinat adalah **data rekaan**.

| Status | Permohonan contoh | Yang bisa ditunjukkan |
| --- | --- | --- |
| Draf | Rumah tinggal, Pancor | Formulir terisi, baru 2 berkas diunggah |
| Diajukan | Rumah tinggal, Pancor | Petugas sudah memeriksa 2 dokumen, sisanya belum |
| Diajukan | Sekretariat karang taruna, Labuhan Lombok | Baru masuk, siap diverifikasi petugas dari awal |
| Perlu perbaikan | Rumah tinggal, Aikmel | DPMPTSP: KTP buram |
| Perlu perbaikan | Rumah tinggal + kandang, Danger | Dinas PUPR: revisi lokasi (sempadan sungai) |
| Perlu perbaikan | Rumah tinggal, Masbagik Utara | Kantah ATR/BPN: bukti tanah tidak terbaca |
| Verifikasi tata ruang | Rumah tinggal + kios, Masbagik Utara | Surat DPMPTSP **belum dibaca** PUPR, **lewat batas layanan** |
| Verifikasi tata ruang | Posyandu, Masbagik Selatan | Surat sudah dibaca, PUPR baru memeriksa 2 dokumen |
| Pertimbangan teknis pertanahan | Masjid, Aikmel | Surat PUPR ke ATR/BPN dibaca, ATR/BPN memeriksa 2 dokumen |
| Balasan PUPR ke DPMPTSP | Lumbung pangan desa, Gereneng | Balasan PTP ATR/BPN belum dibaca PUPR |
| Validasi akhir | TPQ, Danger | Empat surat lengkap, menunggu TTE Kepala Dinas |
| Validasi akhir | Rumah dekat pantai, Labuhan Lombok | Balasan **penolakan** PUPR (sempadan pantai), Kepala Dinas memutuskan |
| Ditolak | Rumah tinggal, Masbagik Selatan | Ditolak DPMPTSP (bukti tanah atas nama orang lain) |
| Ditolak | Gudang alat nelayan, Labuhan Lombok | PTP menolak (tanah sengketa), ditolak Kepala Dinas |
| Terbit | Gedung serbaguna desa, Gereneng | Alur penuh, Surat Izin PKKPR disetujui sebagian, dengan FPR, peta, dan koordinat |
| Terbit | Rumah tinggal, Pancor | Alur penuh, disetujui seluruhnya |

Langkah di bawah memakai permohonan *Sekretariat karang taruna* (baru diajukan) untuk mencoba alur
dari awal sampai terbit.
Untuk berganti akun, klik ikon keluar di pojok kiri bawah sidebar. Supaya lebih cepat, pakai dua
jendela browser (biasa dan penyamaran/incognito).

1. **Pemohon** (`pemohon@sik.test`): buka **Dashboard** atau **Permohonan saya** untuk melihat
   permohonan contoh dan posisi alurnya.
2. **Petugas DPMPTSP** (`petugas@sik.test`): buka **Antrean saya**, pilih permohonan, tandai setiap
   dokumen **Sesuai**. Di **Surat permohonan ke Dinas PUPR**, isi nomor surat, klik **Unduh draf surat**
   (PDF DRAF), unggah surat yang sudah ditandatangani (untuk demo boleh PDF apa saja), lalu klik
   **Kirim surat ke Dinas PUPR**.
3. **Dinas PUPR** (`pupr@sik.test`): buka permohonan dari **Antrean saya** (surat DPMPTSP tercatat
   **Dibaca**). Tandai setiap dokumen **Sesuai**, pilih **Sesuai tata ruang (RTRW)**. Kantah ATR/BPN
   tujuan sudah terisi. Tulis hasil kajian. Di **Data untuk Surat Izin**, isi minimal **Jenis peruntukan**
   (mis. Kawasan Pertanian (P)); KDB, KLB, KDH, persyaratan, dan peta JPG boleh diisi. Di **Surat
   keluar**, isi nomor dan unggah surat permohonan PTP, lalu klik **Simpan penilaian**.
4. **Kantah ATR/BPN** (`atrbpn@sik.test`): buka permohonan dari **Antrean saya**, tandai setiap
   dokumen **Sesuai**, pilih hasil PTP,
   tulis hasil kajian. Isi **Nomor PTP**, **Tanggal PTP**, dan **Luas tanah yang disetujui** (terisi
   dari luas dimohon); titik koordinat satu per baris, mis. `116.4286555860, -8.5628910461`. Klik
   unggah surat balasan, lalu klik **Kirim balasan PTP** (ke Dinas PUPR).
4b. **Dinas PUPR** lagi: buka permohonan dari **Antrean saya**, pilih persetujuan atau penolakan, unggah
   surat balasan, klik **Kirim balasan ke DPMPTSP**.
5. **Kepala Dinas** (`pimpinan@sik.test`): buka permohonan dari **Antrean saya**, periksa kajian
   teknis dan klik **Pratinjau draf izin** (PDF berwatermark DRAF). Pilih keputusan, isi nomor
   Forum Penataan Ruang bila ada, centang pernyataan, lalu klik **Validasi dan tandatangani**. Nomor
   izin dibuat otomatis.
6. **Pemohon**: status menjadi **Terbit**. Klik **Lihat dokumen izin** atau **Unduh izin**. Untuk KKPR
   Nonberusaha, dokumennya berformat PKKPR (halaman utama, Lampiran I peta dan zonasi, Lampiran II
   koordinat) dengan nama, pangkat, NIP Kepala Dinas dan kode QR; pindai QR untuk cek keaslian.
   Lihat [DOKUMEN_IZIN.md](DOKUMEN_IZIN.md).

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
| Kembali ke keadaan awal (16 permohonan contoh dibuat ulang) | `python manage.py buat_akun_demo --reset` | `docker compose exec web python manage.py buat_akun_demo --reset` |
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
- **"... wajib diisi untuk dokumen izin"**: isian wajib Surat Izin belum diisi (PUPR: jenis
  peruntukan; ATR/BPN: nomor, tanggal, luas PTP). Isian lain di form perlu diisi ulang.
- **Tombol Validasi dan tandatangani tidak muncul**: tombol hanya tampil untuk Kepala Dinas dan hanya
  setelah Kantah ATR/BPN menyampaikan hasil PTP.
- **Email notifikasi tidak masuk**: selama `EMAIL_HOST` kosong, email hanya tercetak di terminal
  `runserver`. Lihat [PANDUAN_EMAIL.md](PANDUAN_EMAIL.md).
