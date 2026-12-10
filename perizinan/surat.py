"""Format surat antar-instansi (contoh: Format_Permohonan_PMTP_ke_PUPR.pdf).

Mode semi otomatis (sekarang): sistem membuat DRAF surat, pengirim menandatangani di luar aplikasi
lalu mengunggah hasilnya. Mode otomatis (rencana, MODE_SURAT=otomatis): surat yang sama dibuat
sistem lalu ditandatangani lewat penyedia TTE (perizinan/tte.py) dan langsung dikirim.

Format surat lain (PUPR ke ATR/BPN, balasan PTP, balasan PUPR) didaftarkan di PEMBUAT_SURAT begitu
formatnya tersedia.
"""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils.formats import date_format
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from akun.models import Peran, User
from perizinan.models import JenisSurat

LEBAR = 170 * mm
G = ParagraphStyle("surat", fontName="Times-Roman", fontSize=12, leading=17)
G_RATA = ParagraphStyle("surat_rata", parent=G, alignment=TA_JUSTIFY, firstLineIndent=12 * mm)
G_TENGAH = ParagraphStyle("surat_tengah", parent=G, alignment=TA_CENTER)
G_MIRING_TEBAL = ParagraphStyle("surat_salam", parent=G, fontName="Times-BoldItalic")
G_KECIL = ParagraphStyle("surat_kecil", parent=G, fontSize=10.5, leading=13)
G_KOP1 = ParagraphStyle("kop1", parent=G, fontName="Times-Bold", fontSize=15, leading=18, alignment=TA_CENTER)
G_KOP2 = ParagraphStyle("kop2", parent=G, fontName="Times-Bold", fontSize=12.5, leading=15, alignment=TA_CENTER)
G_KOP3 = ParagraphStyle("kop3", parent=G, fontName="Times-Italic", fontSize=10, leading=12, alignment=TA_CENTER)


def _tgl(tanggal):
    return date_format(tanggal, "j F Y") if tanggal else ""


def penandatangan_dpmptsp():
    """Kepala Dinas DPMPTSP (akun Pimpinan aktif pertama) untuk blok tanda tangan draf."""
    return User.objects.filter(peran=Peran.PIMPINAN, is_active=True).order_by("pk").first()


def kop_dinas(instansi=None, dinas=None, alamat=None, lambang=True):
    """Kop surat. Bawaan: DPMPTSP dari settings KOP_*; instansi lain mengisi instansi/dinas/alamat."""
    if instansi is None:
        instansi, dinas = settings.KOP_INSTANSI, settings.KOP_DINAS
        alamat = [settings.KOP_ALAMAT, settings.KOP_KONTAK]
    teks = [Paragraph(escape(instansi), G_KOP1), Paragraph(escape(dinas or ""), G_KOP2)]
    teks += [Paragraph(escape(b), G_KOP3) for b in (alamat or []) if b]
    lambang = Path(settings.KOP_LAMBANG) if lambang and settings.KOP_LAMBANG else None
    if lambang and lambang.is_file():
        gambar = Image(str(lambang))
        skala = 24 * mm / gambar.imageHeight
        gambar.drawHeight, gambar.drawWidth = 24 * mm, gambar.imageWidth * skala
        kop = Table([[gambar, teks]], colWidths=[28 * mm, LEBAR - 28 * mm])
        kop.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        isi = [kop]
    else:
        isi = teks
    return isi + [
        Spacer(1, 2 * mm),
        HRFlowable(width="100%", thickness=2, color=colors.black, spaceAfter=1),
        HRFlowable(width="100%", thickness=0.6, color=colors.black, spaceAfter=4 * mm),
    ]


def _blok_ttd(jabatan, penanda):
    baris = [Paragraph(escape(j), G_TENGAH) for j in jabatan]
    baris.append(Spacer(1, 22 * mm))
    if penanda:
        baris.append(Paragraph(f"<b><u>{escape(penanda.nama)}</u></b>", G_TENGAH))
        if penanda.pangkat:
            baris.append(Paragraph(escape(penanda.pangkat), G_TENGAH))
        if penanda.nip:
            baris.append(Paragraph(f"NIP. {escape(penanda.nip)}", G_TENGAH))
    else:
        baris.append(Paragraph("(.........................................)", G_TENGAH))
    tabel = Table([["", baris]], colWidths=[LEBAR - 90 * mm, 90 * mm])
    tabel.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return tabel


def _kepala_surat(nomor, tanggal, lampiran, perihal, tempat="Selong"):
    tabel = Table(
        [[Paragraph(a, G), Paragraph(":", G), Paragraph(escape(b), G)] for a, b in (
            ("Nomor", nomor), ("Lampiran", lampiran), ("Perihal", perihal))],
        colWidths=[24 * mm, 5 * mm, LEBAR - 29 * mm], hAlign="LEFT",
    )
    tabel.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    tempat = Paragraph(f"{escape(tempat)}, {escape(_tgl(tanggal))}", ParagraphStyle("kanan", parent=G, alignment=2))
    return [tempat, Spacer(1, 4 * mm), tabel, Spacer(1, 5 * mm)]


def _lampiran(permohonan, nomor):
    p = permohonan
    baris = [
        ("Nomor registrasi", p.nomor_registrasi),
        ("Pemohon", p.pemohon.nama + (f", selaku {p.selaku}" if p.selaku else "")),
        ("Jenis izin", p.jenis_izin.nama),
        ("Rencana kegiatan", p.rencana_kegiatan),
        ("Alamat lokasi", p.lokasi_alamat),
        ("Desa/Kelurahan", p.kelurahan_nama),
        ("Kecamatan", p.kecamatan.nama if p.kecamatan else ""),
        ("Luas area dimohon", f"{p.luas_tanah:,.2f} m²".replace(",", "#").replace(".", ",").replace("#", ".")
         if p.luas_tanah is not None else ""),
        ("Titik koordinat", p.koordinat),
    ]
    tabel = Table([[Paragraph(escape(a), G_KECIL), Paragraph(escape(str(b or "-")), G_KECIL)] for a, b in baris],
                  colWidths=[45 * mm, LEBAR - 45 * mm])
    tabel.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    dokumen = [d.syarat.nama for d in p.dokumen.select_related("syarat")]
    return [
        PageBreak(),
        Paragraph(f"Lampiran surat Nomor: {escape(nomor)}", G_KECIL),
        Spacer(1, 4 * mm),
        Paragraph("<b>DATA PERMOHONAN DAN LOKASI</b>", G_TENGAH),
        Spacer(1, 3 * mm),
        tabel,
        Spacer(1, 4 * mm),
        Paragraph("Berkas permohonan terlampir:", G_KECIL),
        *([Paragraph(f"{i}. {escape(n)}", G_KECIL) for i, n in enumerate(dokumen, 1)]
          or [Paragraph("-", G_KECIL)]),
    ]


def draf_permohonan_pupr(permohonan, instansi, nomor, tanggal, perihal="Permohonan Pemanfaatan Ruang",
                         draf=True, penanda=None, tanda=None):
    """Surat DPMPTSP kepada Ketua Forum Penataan Ruang cq. Kepala Dinas PUPR (PDF bytes).

    draf=False: tanpa tanda air DRAF (mode otomatis setelah TTE). penanda: penanda tangan (bawaan:
    Kepala Dinas aktif pertama). tanda: tanda air lain, mis. "CONTOH" untuk data demo."""
    p = permohonan
    tujuan = f"Dinas {instansi.singkatan}" if instansi and instansi.singkatan else (instansi.nama if instansi else "Dinas PUPR")
    pemohon = escape(p.pemohon.nama)
    if p.selaku:
        pemohon += f" selaku {escape(p.selaku)}"
    rujukan = ""
    if p.nomor_surat_pemohon:
        rujukan += f" Nomor: {escape(p.nomor_surat_pemohon)}"
    if p.tanggal_surat_pemohon:
        rujukan += f" Tanggal {escape(_tgl(p.tanggal_surat_pemohon))}"
    isi = kop_dinas() + _kepala_surat(nomor, tanggal, "1 (satu) berkas", perihal)

    yth = Table(
        [[Paragraph("<b>Yth.</b>", G), Paragraph(":", G), [
            Paragraph("<b>Ketua Forum Penataan Ruang</b>", G),
            Paragraph(f"<b>Cq. Kepala {escape(tujuan)}</b>", G),
            Paragraph("<b>Kab. Lombok Timur</b>", G),
            Spacer(1, 4 * mm),
            Paragraph("<b>di</b>", G),
            Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;<b><u>Selong</u></b>", G),
        ]]],
        colWidths=[24 * mm, 5 * mm, LEBAR - 29 * mm], hAlign="LEFT",
    )
    yth.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    badan = Table([[
        "",
        [
            Paragraph("Bismillahirrahmanirrahim", G_MIRING_TEBAL),
            Paragraph("Assalamu'alaikum Wr. Wb.", G_MIRING_TEBAL),
            Spacer(1, 3 * mm),
            Paragraph(
                f"Sesuai surat permohonan pemanfaatan ruang oleh Pemohon atas nama {pemohon}{rujukan} "
                f"perihal Permohonan {escape(p.jenis_izin.nama)} dengan alamat dan Luas area terlampir, "
                "mohon pertimbangan dan informasi lebih lanjut terkait dengan pemanfaatan ruang di Lokasi "
                "yang diajukan oleh Pemohon.", G_RATA),
            Spacer(1, 2 * mm),
            Paragraph("Demikian, atas perhatian dan kerjasamanya disampaikan terima kasih.", G_RATA),
            Spacer(1, 3 * mm),
            Paragraph("Billahitaufiq wal hidayah", G_MIRING_TEBAL),
            Paragraph("Wassalamu'alaikum Wr. Wb.", G_MIRING_TEBAL),
        ],
    ]], colWidths=[29 * mm, LEBAR - 29 * mm])
    badan.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    isi += [
        yth, Spacer(1, 6 * mm), badan, Spacer(1, 6 * mm),
        _blok_ttd(["Kepala Dinas Penanaman Modal dan", "Pelayanan Terpadu Satu Pintu", "Kabupaten Lombok Timur"],
                  penanda or penandatangan_dpmptsp()),
        Spacer(1, 8 * mm),
        Paragraph("<b>Tembusan Yth.:</b>", G_KECIL),
        Paragraph("Bupati Lombok Timur di Selong (sebagai laporan).", G_KECIL),
    ]
    isi += _lampiran(p, nomor)
    return _cetak(isi, f"{'Draf surat' if draf else 'Surat'} {nomor}", draf="DRAF" if draf else tanda)


def surat_umum(kop, nomor, tanggal, perihal, kepada, paragraf, jabatan, penanda, tembusan=(),
               lampiran="-", tempat="Selong", draf=False):
    """draf: False, True (tanda air DRAF), atau teks tanda air lain (mis. "CONTOH")."""
    """Surat dinas sederhana untuk instansi lain (PUPR, ATR/BPN) selama format resminya belum ada.

    kop: argumen kop_dinas (dict); kepada: baris tujuan; paragraf: isi; jabatan: baris jabatan
    penanda tangan; penanda: objek dengan nama/pangkat/nip."""
    isi = kop_dinas(**kop) + _kepala_surat(nomor, tanggal, lampiran, perihal, tempat)
    isi += [Paragraph("Kepada Yth.", G)] + [Paragraph(f"<b>{escape(k)}</b>", G) for k in kepada]
    isi += [Paragraph("di -", G), Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;<b><u>Selong</u></b>", G),
            Spacer(1, 6 * mm)]
    isi += [x for teks in paragraf for x in (Paragraph(escape(teks), G_RATA), Spacer(1, 2 * mm))]
    isi += [Spacer(1, 6 * mm), _blok_ttd(jabatan, penanda)]
    if tembusan:
        isi += [Spacer(1, 8 * mm), Paragraph("<b>Tembusan Yth.:</b>", G_KECIL)]
        isi += [Paragraph(f"{i}. {escape(t)}", G_KECIL) for i, t in enumerate(tembusan, 1)]
    return _cetak(isi, f"Surat {nomor}", draf="DRAF" if draf is True else draf)


def _cetak(isi, judul, draf=None):
    """draf: teks tanda air ("DRAF", "CONTOH"); True = "DRAF"; kosong = tanpa tanda air."""
    from perizinan.dokumen_izin import tanda_air

    teks = "DRAF" if draf is True else draf

    def halaman(kanvas, dok):
        if teks:
            tanda_air(kanvas, teks)

    keluaran = BytesIO()
    SimpleDocTemplate(keluaran, pagesize=A4, title=judul, leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=14 * mm, bottomMargin=16 * mm).build(isi, onFirstPage=halaman,
                                                                      onLaterPages=halaman)
    return keluaran.getvalue()


# Jenis surat -> pembuat draf. Yang belum terdaftar: surat dibuat di luar aplikasi lalu diunggah.
PEMBUAT_SURAT = {
    JenisSurat.PERMOHONAN_PUPR: draf_permohonan_pupr,
}
