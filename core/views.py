from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from akun.models import Peran
from core.admin import admin_sistem


@never_cache
def sehat(request):
    """Dipakai healthcheck Docker. Tidak membocorkan detail."""
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "gagal"}, status=503)
    return JsonResponse({"status": "ok"})


@login_required
def panduan(request):
    """Panduan fitur untuk presentasi dan serah terima. Hanya Admin Sistem."""
    if not admin_sistem(request):
        raise PermissionDenied
    return render(request, "core/panduan.html")


def _bagian_pengguna(user):
    """Bagian panduan izin untuk peran pengguna yang sedang masuk (disorot "Bagian Anda")."""
    if not user.is_authenticated:
        return "pemohon"
    if user.peran == Peran.INSTANSI:
        instansi = user.instansi
        nama = f"{instansi.singkatan} {instansi.nama}".upper() if instansi else ""
        return "atr" if "ATR" in nama or "PERTANAHAN" in nama else "pupr"
    return {Peran.PEMOHON: "pemohon", Peran.PETUGAS: "petugas", Peran.PIMPINAN: "kadis"}.get(user.peran, "")


def panduan_izin(request):
    """Panduan alur izin dari pengajuan sampai terbit, untuk semua peran dan pengunjung publik."""
    from perizinan.models import JenisIzin, StatusPermohonan

    jenis = JenisIzin.objects.filter(kode="KKPR-NB").prefetch_related("syarat").first()
    return render(request, "core/panduan_izin.html", {
        "bagian_anda": _bagian_pengguna(request.user),
        "jenis": jenis,
        "syarat": [s for s in jenis.syarat.all() if s.aktif] if jenis else [],
        "status": StatusPermohonan,
    })
