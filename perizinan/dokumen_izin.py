"""Dokumen izin PDF dengan kode QR untuk cek keaslian (PRD IZ-09).

Langkah 9 alur: Kepala Dinas memvalidasi dan menandatangani secara elektronik di aplikasi. Nama dan
NIP penandatangan dicetak bersama kode QR verifikasi; keasliannya diperiksa lewat halaman verifikasi.
Sertifikat elektronik BSrE belum terhubung: dokumen bertanda tangan dari aplikasi TTE lain boleh
diunggah untuk menggantikan dokumen buatan sistem.
"""

from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.urls import reverse
from django.utils.formats import date_format
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from basisdata.ekspor import gaya_pdf


def url_verifikasi(izin):
    return settings.SITUS_URL + reverse("perizinan:verifikasi_izin", args=[izin.kode_verifikasi])


def _qr(teks, ukuran=32 * mm):
    widget = QrCodeWidget(teks)
    x1, y1, x2, y2 = widget.getBounds()
    gambar = Drawing(ukuran, ukuran, transform=[ukuran / (x2 - x1), 0, 0, ukuran / (y2 - y1), 0, 0])
    gambar.add(widget)
    return gambar


def _luas(n):
    """1234.5 -> '1.234,50 m²'"""
    if n is None:
        return ""
    teks = f"{n:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return f"{teks} m²"


def _blok_ttd(izin, isi_gaya, gaya):
    penanda = izin.ditandatangani_oleh
    if penanda is None:
        return [Spacer(1, 22 * mm), Paragraph("(.........................................)", isi_gaya)]
    nip = f"<br/>NIP. {escape(penanda.nip)}" if penanda.nip else ""
    return [
        Spacer(1, 3 * mm),
        Paragraph("<i>Ditandatangani secara elektronik</i>", gaya["kecil"]),
        Spacer(1, 3 * mm),
        Paragraph(f"<b><u>{escape(penanda.nama)}</u></b>{nip}", isi_gaya),
    ]


TANDA_CONTOH = "CONTOH"


def tanda_air(kanvas, teks):
    """Tulisan miring transparan di tengah halaman (DRAF / CONTOH)."""
    kanvas.saveState()
    kanvas.setFont("Helvetica-Bold", 90 if len(teks) <= 4 else 76)
    kanvas.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.12))
    kanvas.translate(A4[0] / 2, A4[1] / 2)
    kanvas.rotate(45)
    kanvas.drawCentredString(0, 0, teks)
    kanvas.restoreState()


def buat_pdf(izin, draf=False):
    """Dokumen izin sesuai format jenis izinnya. draf=True: pratinjau sebelum TTE (tanpa QR).

    Izin dari data demo selalu bertanda air CONTOH: data demo boleh ada di server production, dan
    dokumennya tidak boleh bisa dipakai seolah izin yang sah."""
    from akun import demo
    from perizinan import dokumen_pkkpr
    from perizinan.models import FormatDokumen

    contoh = demo.adalah_permohonan_demo(izin.permohonan)
    if izin.permohonan.jenis_izin.format_dokumen == FormatDokumen.PKKPR:
        if draf:
            return dokumen_pkkpr.buat_pdf(izin, draf=True, contoh=contoh)
        return dokumen_pkkpr.buat_pdf(izin, qr=_qr(url_verifikasi(izin), 28 * mm),
                                      url_verifikasi=url_verifikasi(izin), contoh=contoh)
    return _buat_pdf_umum(izin, draf, contoh)


def _buat_pdf_umum(izin, draf=False, contoh=False):
    p = izin.permohonan
    pemohon = p.pemohon
    gaya = gaya_pdf()
    isi_gaya = ParagraphStyle("isi", parent=gaya["normal"], fontSize=10.5, leading=15)
    tengah = ParagraphStyle("tengah", parent=isi_gaya, alignment=1)

    def baris(label, nilai):
        return [Paragraph(escape(label), isi_gaya), Paragraph(escape(str(nilai or "-")), isi_gaya)]

    lokasi = ", ".join(
        x for x in [p.lokasi_alamat, p.kelurahan_nama, p.kecamatan.nama if p.kecamatan else ""] if x
    )
    data = [
        baris("Nama pemohon", pemohon.nama),
        baris("NIK" if pemohon.nik else "NPWP", pemohon.nik or pemohon.npwp),
        baris("Alamat pemohon", pemohon.alamat),
        baris("Lokasi objek", f"{lokasi}, Kabupaten Lombok Timur" if lokasi else ""),
        baris("Luas tanah", _luas(p.luas_tanah)),
        baris("Titik koordinat", p.koordinat),
        baris("Rencana kegiatan", p.rencana_kegiatan),
        baris("Nomor registrasi", p.nomor_registrasi),
    ]
    tabel = Table(data, colWidths=[46 * mm, 124 * mm], hAlign="LEFT")
    tabel.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))

    tanggal = date_format(izin.tanggal_terbit, "j F Y")
    ttd = Table(
        [[
            [Paragraph("<b>DRAF</b> · belum ditandatangani", gaya["kecil"])] if draf else
            [_qr(url_verifikasi(izin)),
             Paragraph("Pindai untuk memeriksa keaslian dokumen", gaya["kecil"])],
            [Paragraph(f"Ditetapkan di Selong<br/>pada tanggal {escape(tanggal)}", isi_gaya),
             Spacer(1, 4 * mm),
             Paragraph(escape(settings.PEJABAT_IZIN), isi_gaya),
             *_blok_ttd(izin, isi_gaya, gaya)],
        ]],
        colWidths=[60 * mm, 110 * mm],
    )
    ttd.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))

    isi = [
        Paragraph(escape(settings.KOP_INSTANSI), gaya["kop1"]),
        Paragraph(escape(settings.KOP_DINAS), gaya["kop2"]),
        Paragraph(escape(settings.KOP_ALAMAT), gaya["kop3"]),
        Spacer(1, 2 * mm),
        HRFlowable(width="100%", thickness=1.6, color=colors.black, spaceAfter=1),
        HRFlowable(width="100%", thickness=0.5, color=colors.black, spaceAfter=8 * mm),
        Paragraph(escape(p.jenis_izin.nama.upper()), gaya["judul"]),
        Paragraph(f"Nomor: {escape(izin.nomor_izin)}", tengah),
        Spacer(1, 8 * mm),
        Paragraph(
            "Berdasarkan permohonan yang telah diverifikasi dan memenuhi ketentuan, "
            "DPMPTSP Kabupaten Lombok Timur memberikan "
            f"{escape(p.jenis_izin.nama)} kepada:",
            isi_gaya,
        ),
        Spacer(1, 4 * mm),
        tabel,
        Spacer(1, 6 * mm),
        Paragraph(
            "Izin ini berlaku untuk lokasi dan kegiatan sebagaimana tersebut di atas dan dapat "
            "ditinjau kembali apabila di kemudian hari terdapat kekeliruan atau pelanggaran.",
            isi_gaya,
        ),
        Spacer(1, 10 * mm),
        ttd,
        Spacer(1, 6 * mm),
        Paragraph(
            "Keaslian dokumen dapat diperiksa di " + escape(url_verifikasi(izin)), gaya["kecil"]
        ),
    ]
    keluaran = BytesIO()
    dokumen = SimpleDocTemplate(
        keluaran, pagesize=A4, title=f"{p.jenis_izin.nama} {izin.nomor_izin}",
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
    )
    if contoh:
        def halaman(kanvas, _dok):
            tanda_air(kanvas, TANDA_CONTOH)
        dokumen.build(isi, onFirstPage=halaman, onLaterPages=halaman)
    else:
        dokumen.build(isi)
    return keluaran.getvalue()
