from django.contrib import admin

from core.admin import AdminSistemMixin
from perizinan.models import JenisIzin, PenomoranIzin, SyaratIzin, TemplateEmail


class SyaratInline(admin.TabularInline):
    model = SyaratIzin
    extra = 1
    fields = ["nama", "keterangan", "wajib", "berlaku_untuk", "aktif", "urutan"]

    def has_view_permission(self, request, obj=None):
        return True

    def has_add_permission(self, request, obj=None):
        return True

    def has_change_permission(self, request, obj=None):
        return True

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(JenisIzin)
class JenisIzinAdmin(AdminSistemMixin, admin.ModelAdmin):
    list_display = [
        "nama", "kode", "perlu_kajian_teknis", "instansi", "instansi_pertanahan", "sla_hari", "aktif",
        "urutan",
    ]
    list_filter = ["aktif", "perlu_kajian_teknis", "format_dokumen"]
    inlines = [SyaratInline]
    fieldsets = [
        (None, {"fields": ["nama", "kode", "keterangan", "aktif", "urutan", "sla_hari"]}),
        ("Alur", {"fields": ["perlu_kajian_teknis", "instansi", "instansi_pertanahan"]}),
        ("Dokumen izin", {
            "description": "Teks tetap yang dicetak di Surat Izin. Isian per permohonan (data tata ruang, "
            "PTP, FPR) diisi Dinas PUPR, Kantah ATR/BPN, dan Kepala Dinas di aplikasi.",
            "fields": [
                "format_dokumen", "format_nomor", "judul_dokumen", "dasar_hukum", "pertimbangan",
                "ketentuan_lainnya", "jabatan_penandatangan", "tembusan", "sumber_data_peta",
            ],
        }),
    ]


@admin.register(PenomoranIzin)
class PenomoranIzinAdmin(AdminSistemMixin, admin.ModelAdmin):
    list_display = ["jenis_izin", "tahun", "terakhir"]
    list_filter = ["tahun"]


@admin.register(TemplateEmail)
class TemplateEmailAdmin(AdminSistemMixin, admin.ModelAdmin):
    list_display = ["kode", "subjek"]
