# Alur Proses Perizinan

``` mermaid
flowchart TD
    A([1. MULAI]) --> B["2. PEMOHON:<br/>Mengajukan permohonan &amp; unggah berkas di sistem OSS RBA (untuk PKKPR) atau portal perizinan DPMPTSP Kab. Lombok Timur"]
    B --> C["3. DPMPTSP KAB. LOMBOK TIMUR:<br/>Verifikasi kelengkapan administrasi dokumen"]
    C --> D{"4. Lengkap?"}
    D -- "Tidak" --> E["Dikembalikan ke Pemohon untuk Perbaikan via Sistem"]
    E -.-> B
    D -- "Ya" --> F["5. DPMPTSP KAB. LOMBOK TIMUR:<br/>Meneruskan berkas &amp; permintaan kajian teknis ke Dinas PUPR Kab. Lombok Timur"]
    F --> G["6. DINAS PUPR KAB. LOMBOK TIMUR:<br/>Verifikasi teknis kesesuaian tata ruang (RTRW) &amp; membuat surat permohonan Pertimbangan Teknis Pertanahan (PTP) ke Kantah ATR/BPN"]
    G --> H{"7. Sesuai Tata Ruang?"}
    H -- "Tidak" --> I["Ditolak / Revisi Rencana Lokasi"]
    H -- "Ya" --> J["8. KANTAH ATR/BPN KAB. LOMBOK TIMUR:<br/>Menerima permohonan untuk proses Pertimbangan Teknis Pertanahan (PTP) &amp; menyampaikan hasil kajian ke DPMPTSP"]
    J --> K["9. KEPALA DINAS DPMPTSP: Validasi akhir &amp; penandatanganan elektronik (TTE)"]
    K --> L["10. PEMOHON:<br/>Penerbitan &amp; unduh Surat Izin Non-Berusaha"]
    L --> M([11. SELESAI])
```

## Uraian tahapan

1.  **Mulai.**
2.  **Pemohon:** Mengajukan permohonan dan mengunggah berkas di sistem
    OSS RBA (untuk PKKPR) atau portal perizinan DPMPTSP Kabupaten Lombok
    Timur.
3.  **DPMPTSP Kabupaten Lombok Timur:** Memverifikasi kelengkapan
    administrasi dokumen.
4.  **Pemeriksaan kelengkapan dokumen:**
    -   **Tidak lengkap:** Berkas dikembalikan kepada pemohon untuk
        diperbaiki melalui sistem, kemudian pemohon mengajukan kembali.
    -   **Lengkap:** Proses dilanjutkan ke Dinas PUPR Kabupaten Lombok
        Timur.
5.  **DPMPTSP Kabupaten Lombok Timur:** Meneruskan berkas dan permintaan
    kajian teknis ke Dinas PUPR Kabupaten Lombok Timur.
6.  **Dinas PUPR Kabupaten Lombok Timur:** Memverifikasi kesesuaian tata
    ruang (RTRW) dan membuat surat permohonan Pertimbangan Teknis
    Pertanahan (PTP) ke Kantah ATR/BPN.
7.  **Pemeriksaan kesesuaian tata ruang:**
    -   **Tidak sesuai:** Ditolak / revisi rencana lokasi.
    -   **Sesuai:** Proses dilanjutkan ke Kantah ATR/BPN Kabupaten
        Lombok Timur.
8.  **Kantah ATR/BPN Kabupaten Lombok Timur:** Menerima permohonan untuk
    proses Pertimbangan Teknis Pertanahan (PTP) dan menyampaikan hasil
    kajian ke DPMPTSP.
9.  **Kepala Dinas DPMPTSP:** Melakukan validasi akhir dan
    penandatanganan elektronik (TTE).
10. **Pemohon:** Melakukan penerbitan dan mengunduh Surat Izin
    Non-Berusaha.
11. **Selesai.**
