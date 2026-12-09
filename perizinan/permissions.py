"""Semua aturan akses permohonan dan berkas. View tidak mengecek peran sendiri."""

from django.db.models import Q

from akun.models import Peran
from perizinan.models import Permohonan, StatusPermohonan

S = StatusPermohonan


def permohonan_terlihat(pengguna):
    """Queryset permohonan yang boleh dilihat.

    - Petugas DPMPTSP: semua yang sudah diajukan, plus draf yang ia buat untuk pemohon.
    - Instansi teknis (Dinas PUPR, Kantah ATR/BPN): hanya yang pernah diteruskan ke instansinya.
    - Pemohon: miliknya sendiri.
    - Pimpinan (Kepala Dinas): yang menunggu validasi akhir dan yang pernah ia putuskan.
    - Admin Sistem: tidak melihat data rinci; cukup laporan agregat.
    """
    semua = Permohonan.objects.select_related("pemohon", "jenis_izin", "kecamatan")
    if pengguna.peran == Peran.PETUGAS:
        return semua.filter(~Q(status=S.DRAF) | Q(dibuat_oleh=pengguna))
    if pengguna.peran == Peran.INSTANSI and pengguna.instansi_id:
        return semua.filter(
            Q(instansi_penilai_id=pengguna.instansi_id)
            | Q(penilaian__instansi_id=pengguna.instansi_id)
            | Q(surat__ke_instansi_id=pengguna.instansi_id)
        ).distinct()
    if pengguna.peran == Peran.PEMOHON:
        return semua.filter(pemohon__user=pengguna)
    if pengguna.peran == Peran.PIMPINAN:
        return semua.filter(Q(status=S.DISETUJUI) | Q(riwayat__verifikator=pengguna)).distinct()
    return semua.none()


def bisa_lihat(pengguna, permohonan):
    return permohonan_terlihat(pengguna).filter(pk=permohonan.pk).exists()


def bisa_perbaiki(pengguna, permohonan):
    if not permohonan.bisa_diperbaiki:
        return False
    if permohonan.pemohon.user_id == pengguna.pk:
        return True
    return pengguna.peran == Peran.PETUGAS and permohonan.dibuat_oleh_id == pengguna.pk


def bisa_verifikasi(pengguna, permohonan):
    """Petugas DPMPTSP: verifikasi kelengkapan administrasi (langkah 3-5)."""
    return pengguna.peran == Peran.PETUGAS and permohonan.status == S.DIAJUKAN


def bisa_validasi(pengguna, permohonan):
    """Kepala Dinas DPMPTSP: validasi akhir dan TTE setelah hasil PTP diterima (langkah 9)."""
    return pengguna.peran == Peran.PIMPINAN and permohonan.status == S.DISETUJUI


def bisa_cek_dokumen(pengguna, permohonan):
    return pengguna.peran == Peran.PETUGAS and permohonan.status == S.DIAJUKAN


def bisa_nilai(pengguna, permohonan):
    """Hanya instansi yang sedang dituju: Dinas PUPR (tata ruang), Kantah ATR/BPN (PTP), lalu
    Dinas PUPR lagi (balasan ke DPMPTSP)."""
    return (
        pengguna.peran == Peran.INSTANSI
        and pengguna.instansi_id is not None
        and permohonan.status in (S.PENILAIAN_TEKNIS, S.KAJIAN_PERTANAHAN, S.TANGGAPAN_PUPR)
        and permohonan.instansi_penilai_id == pengguna.instansi_id
    )


def bisa_cek_dokumen_instansi(pengguna, permohonan):
    """Dinas PUPR dan Kantah ATR/BPN memeriksa ulang dokumen pemohon pada tahap kajiannya."""
    return bisa_nilai(pengguna, permohonan) and permohonan.status in (S.PENILAIAN_TEKNIS, S.KAJIAN_PERTANAHAN)


def bisa_lihat_surat(pengguna, permohonan):
    """Surat antar-instansi hanya untuk DPMPTSP, instansi teknis, dan Kepala Dinas (bukan pemohon)."""
    return pengguna.pemeriksa and bisa_lihat(pengguna, permohonan)


def bisa_lihat_laporan(pengguna):
    return pengguna.is_superuser or pengguna.peran in (Peran.PETUGAS, Peran.PIMPINAN, Peran.ADMIN)


def bisa_ganti_dokumen_izin(pengguna, permohonan):
    return pengguna.peran in (Peran.PETUGAS, Peran.PIMPINAN) and permohonan.status == S.TERBIT
