"""Penyedia tanda tangan elektronik (TTE) untuk mode surat otomatis.

Belum terhubung ke penyedia mana pun. Rencana: BSrE (Balai Sertifikasi Elektronik) lewat API
esign-client milik Pemda, dengan NIK + passphrase penandatangan dimasukkan saat menandatangani
(passphrase tidak pernah disimpan).

Alur otomatis yang disiapkan:
  1. perizinan/surat.py membuat surat (PEMBUAT_SURAT) tanpa watermark DRAF.
  2. tandatangani(pdf, penanda, passphrase) mengembalikan PDF bertanda tangan elektronik.
  3. services._buat_surat menyimpan hasilnya dengan dibuat_sistem=True.
Selama MODE_SURAT=semi, aplikasi memakai surat bertanda tangan yang diunggah pengirim.
"""

from django.conf import settings


class TTEBelumTersedia(Exception):
    """Penyedia TTE belum dikonfigurasi."""


def tersedia():
    return settings.MODE_SURAT == "otomatis" and bool(settings.TTE_PENYEDIA)


def tandatangani(pdf, penanda, passphrase):
    """PDF bertanda tangan elektronik. Diisi saat integrasi penyedia TTE (mis. BSrE) siap."""
    raise TTEBelumTersedia(
        "Tanda tangan elektronik di aplikasi belum terhubung. Unggah surat yang sudah ditandatangani."
    )
