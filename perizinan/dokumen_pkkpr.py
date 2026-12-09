"""Dokumen izin format PKKPR Nonberusaha (contoh: format_izin.html).

Isi dokumen diambil dari tiga sumber:
- data permohonan dan pemohon (diisi pemohon),
- DataTeknis (diisi Dinas PUPR, Kantah ATR/BPN, dan Kepala Dinas di tahap masing-masing),
- teks tetap JenisIzin (judul, dasar hukum, pertimbangan, ketentuan lainnya, tembusan), diatur Admin.

isi_dokumen() menyusun isinya sebagai data biasa (mudah diuji); buat_pdf() mencetaknya.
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
    CondPageBreak,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from perizinan.models import DataTeknis, Keputusan, TahapPenilaian

KOSONG = "-"
LEBAR = 170 * mm  # A4 dikurangi margin kiri-kanan 20 mm

# Gaya huruf mengikuti dokumen dinas: Times, 11 pt.
G_ISI = ParagraphStyle("isi", fontName="Times-Roman", fontSize=11, leading=14.5)
G_RATA = ParagraphStyle("rata", parent=G_ISI, alignment=TA_JUSTIFY)
G_TENGAH = ParagraphStyle("tengah", parent=G_ISI, alignment=TA_CENTER)
G_KOP = ParagraphStyle("kop", parent=G_ISI, fontName="Times-Bold", alignment=TA_CENTER, leading=14)
G_KECIL = ParagraphStyle("kecil", parent=G_ISI, fontSize=9, leading=11)
G_KECIL_MIRING = ParagraphStyle("kecil_miring", parent=G_KECIL, fontName="Times-Italic")
G_SUB = ParagraphStyle("sub", parent=G_ISI, leftIndent=12, firstLineIndent=0)
SUB = "\t"  # label yang diawali tab dicetak menjorok (sub-butir a, b, c)


def _t(teks):
    return escape(str(teks)) if teks not in (None, "") else KOSONG


def _baris(teks):
    return [b.strip() for b in (teks or "").splitlines() if b.strip()]


def _tanggal(tanggal):
    return date_format(tanggal, "j F Y") if tanggal else ""


def _luas(n):
    if n is None:
        return KOSONG
    teks = f"{n:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    if teks.endswith(",00"):
        teks = teks[:-3]
    return f"{teks} m²"


def _ada(nilai):
    return "Ada" if nilai else KOSONG


def _nama_kantah(permohonan):
    ptp = permohonan.penilaian.filter(tahap=TahapPenilaian.PERTANAHAN).select_related("instansi").last()
    return ptp.instansi.nama if ptp else "Kantor Pertanahan Kabupaten Lombok Timur"


def isi_dokumen(izin):
    """Seluruh isi dokumen sebagai data (teks sudah final, belum di-escape)."""
    p = izin.permohonan
    jenis = p.jenis_izin
    pemohon = p.pemohon
    data = getattr(p, "data_teknis", None) or DataTeknis(permohonan=p)
    kantah = _nama_kantah(p)

    kalimat_ptp = (
        f"Pertimbangan Teknis Pertanahan PKKPR Untuk Kegiatan Non Berusaha, {kantah} Nomor "
        f"{data.nomor_ptp}, tanggal {_tanggal(data.tanggal_ptp)}"
        if data.nomor_ptp else ""
    )
    pertimbangan = _baris(jenis.pertimbangan)
    if data.nomor_ptp:
        pertimbangan.append(
            f"Pertimbangan Teknis Pertanahan Kabupaten Lombok Timur untuk Kegiatan Penerbitan "
            f"Kesesuaian Kegiatan Pemanfaatan Ruang Nomor: {data.nomor_ptp}, tanggal "
            f"{_tanggal(data.tanggal_ptp)};"
        )
    if data.nomor_fpr:
        fpr = (f"Pertimbangan Forum Penataan Ruang (FPR) Kabupaten Lombok Timur Nomor: {data.nomor_fpr}"
               + (f" Tanggal {_tanggal(data.tanggal_fpr)}" if data.tanggal_fpr else "")
               + (f" perihal {data.perihal_fpr}" if data.perihal_fpr else "") + ".")
        pertimbangan.append(fpr)

    persyaratan = _baris(data.persyaratan_pelaksanaan)
    if kalimat_ptp:
        persyaratan.append(f"Pemohon wajib mentaati ketentuan yang tertuang dalam {kalimat_ptp}")

    intensitas = [
        f"{label} adalah {nilai}" for label, nilai in [
            ("Koefisien Dasar Bangunan (KDB) maksimum", data.kdb_maks),
            ("Koefisien Lantai Bangunan (KLB) maksimum", data.klb_maks),
            ("Koefisien Dasar Hijau (KDH) minimal", data.kdh_min),
        ] if nilai
    ]
    keterangan_lain = []
    if intensitas:
        keterangan_lain.append(("Intensitas Pemanfaatan Ruang:", intensitas))
    if kalimat_ptp:
        keterangan_lain.append((f"Pemohon wajib mentaati semua ketentuan yang tertuang dalam {kalimat_ptp}; dan", []))
    keterangan_lain.append(("Penyalahgunaan KKPR menjadi tanggung jawab penuh pemegang KKPR.", []))

    penanda = izin.ditandatangani_oleh
    return {
        "nomor": izin.nomor_izin,
        "judul": _baris(jenis.judul_dokumen) or [jenis.nama.upper()],
        "dasar_hukum": jenis.dasar_hukum,
        "pemohon": {
            "nama": pemohon.nama,
            "atas_nama": p.bertindak_atas_nama,
            "identitas": ("NPWP", pemohon.npwp) if pemohon.npwp else ("NIK", pemohon.nik),
            "alamat": pemohon.alamat,
            "telepon": pemohon.hp,
            "email": pemohon.user.email,
        },
        "kegiatan": p.rencana_kegiatan,
        "lokasi": [
            ("Alamat", p.lokasi_alamat),
            ("Desa / Kelurahan", p.kelurahan_nama),
            ("Kecamatan", p.kecamatan.nama if p.kecamatan else ""),
            ("Kabupaten / Kota", "Lombok Timur"),
            ("Provinsi", "Nusa Tenggara Barat"),
            ("Koordinat Geografis yang dimohon", _ada(p.koordinat or data.koordinat_disetujui)),
        ],
        "dimohon": [
            ("Luas tanah yang dimohon", _luas(p.luas_tanah)),
            ("Ketinggian minimal yang dimohon", p.ketinggian_min),
            ("Ketinggian maksimal yang dimohon", p.ketinggian_maks),
            ("Rencana teknis bangunan dan/atau rencana induk kawasan", _ada(p.ada_rencana_teknis)),
        ],
        "keputusan": data.keputusan,
        "ketentuan": [
            ("Koordinat Geografis yang disetujui", "Terlampir" if data.titik_koordinat() else KOSONG),
            ("Luas Tanah yang disetujui", _luas(data.luas_disetujui)),
            ("Jenis Peruntukan Pemanfaatan Ruang", data.peruntukan_ruang),
            ("Jenis Kegiatan", p.rencana_kegiatan),
            ("Koefisien Dasar Bangunan Maksimum", data.kdb_maks),
            ("Koefisien Lantai Bangunan Maksimum", data.klb_maks),
            ("Indikasi Program Pemanfaatan Ruang", data.indikasi_program),
        ],
        "persyaratan": persyaratan,
        "informasi_tambahan": [
            ("Garis Sempadan Bangunan Minimum", data.gsb_min),
            ("Jarak Bebas Bangunan Minimum", data.jarak_bebas_min),
            ("Koefisien Dasar Hijau Minimum", data.kdh_min),
            ("Koefisien Tapak Basement Minimum", data.ktb_min),
            ("Jaringan Utilitas Kota", data.jaringan_utilitas),
        ],
        "pertimbangan": pertimbangan,
        "pertimbangan_lampiran": [b for b in [(_baris(jenis.pertimbangan) or [""])[0], kalimat_ptp] if b],
        "ketentuan_lainnya": _baris(jenis.ketentuan_lainnya),
        "tanggal": _tanggal(izin.tanggal_terbit),
        "jabatan": _baris(jenis.jabatan_penandatangan) or [settings.PEJABAT_IZIN],
        "penanda": {
            "nama": penanda.nama, "pangkat": penanda.pangkat, "nip": penanda.nip,
        } if penanda else None,
        "tembusan": _baris(jenis.tembusan),
        "nama_lampiran": f"{(p.rencana_kegiatan or jenis.nama).upper()} an. {pemohon.nama}",
        "peta": data.peta_delineasi if data.peta_delineasi else None,
        "sumber_peta": jenis.sumber_data_peta,
        "peraturan_zonasi": data.peraturan_zonasi,
        "keterangan_lain": keterangan_lain,
        "titik": data.titik_koordinat(),
    }


# ---------------------------------------------------------------- cetak

def _tabel_data(baris):
    """baris: [(no, label, nilai_flowable_atau_teks), ...]; label boleh menjorok (sub-butir)."""
    isi = []
    for no, label, nilai in baris:
        sel_nilai = nilai if not isinstance(nilai, str) else Paragraph(nilai, G_ISI)
        gaya_label = G_SUB if label.startswith(SUB) else G_ISI
        isi.append([Paragraph(no, G_ISI), Paragraph(label.lstrip(SUB), gaya_label),
                    Paragraph(":" if label else "", G_ISI), sel_nilai])
    tabel = Table(isi, colWidths=[9 * mm, 66 * mm, 5 * mm, LEBAR - 80 * mm], hAlign="LEFT")
    tabel.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    return tabel


def _daftar_bernomor(butir, mulai=1, gaya=G_RATA, lebar=LEBAR):
    if not butir:
        return Spacer(1, 0)
    tabel = Table(
        [[Paragraph(f"{i}.", gaya), Paragraph(escape(b), gaya)] for i, b in enumerate(butir, mulai)],
        colWidths=[8 * mm, lebar - 8 * mm], hAlign="LEFT",
    )
    tabel.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
    ]))
    return tabel


def _kotak(isi, padding=8):
    tabel = Table([[isi]], colWidths=[LEBAR])
    tabel.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
        ("LEFTPADDING", (0, 0), (-1, -1), padding),
        ("RIGHTPADDING", (0, 0), (-1, -1), padding),
        ("TOPPADDING", (0, 0), (-1, -1), padding),
        ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
    ]))
    return tabel


def _blok_ttd(isi, qr, draf):
    baris = [Paragraph(escape(j), G_TENGAH) for j in isi["jabatan"]]
    penanda = isi["penanda"]
    if draf or penanda is None:
        baris += [Spacer(1, 16 * mm), Paragraph("<i>(belum ditandatangani)</i>", G_TENGAH)]
    else:
        baris += [
            Spacer(1, 2 * mm),
            Paragraph("<i>Ditandatangani secara elektronik</i>", ParagraphStyle(
                "ttd", parent=G_KECIL_MIRING, alignment=TA_CENTER)),
            Spacer(1, 2 * mm),
            Paragraph(f"<b><u>{escape(penanda['nama'])}</u></b>", G_TENGAH),
        ]
        if penanda["pangkat"]:
            baris.append(Paragraph(escape(penanda["pangkat"]), G_TENGAH))
        if penanda["nip"]:
            baris.append(Paragraph(f"NIP. {escape(penanda['nip'])}", G_TENGAH))
    kiri = [qr, Paragraph("Pindai untuk memeriksa keaslian dokumen", G_KECIL)] if qr else ""
    tabel = Table([[kiri, baris]], colWidths=[LEBAR - 95 * mm, 95 * mm])
    tabel.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    return tabel


def _kepala_lampiran(romawi, isi):
    return [Paragraph(t, G_TENGAH) for t in [
        f"<b>LAMPIRAN {romawi}</b>", *[escape(j) for j in isi["judul"]], f"Nomor: {escape(isi['nomor'])}",
    ]]


def _gambar_peta(berkas):
    try:
        with berkas.open("rb") as f:
            gambar = Image(BytesIO(f.read()))
    except (OSError, ValueError):
        return None
    skala = min(LEBAR / gambar.imageWidth, 150 * mm / gambar.imageHeight)
    gambar.drawWidth = gambar.imageWidth * skala
    gambar.drawHeight = gambar.imageHeight * skala
    return gambar


def _kop():
    isi = []
    lambang = Path(settings.KOP_LAMBANG) if settings.KOP_LAMBANG else None
    if lambang and lambang.is_file():
        gambar = Image(str(lambang))
        skala = 18 * mm / gambar.imageHeight
        gambar.drawHeight, gambar.drawWidth = 18 * mm, gambar.imageWidth * skala
        isi += [gambar, Spacer(1, 2 * mm)]
    isi.append(Paragraph(escape(settings.KOP_INSTANSI), G_KOP))
    return isi


def buat_pdf(izin, qr=None, url_verifikasi="", draf=False):
    isi = isi_dokumen(izin)
    pmh = isi["pemohon"]
    r = []

    # Halaman utama --------------------------------------------------------
    r += _kop()
    r += [Paragraph(escape(j), G_KOP) for j in isi["judul"]]
    r += [Paragraph(f"Nomor: {escape(isi['nomor'])}", G_KOP), Spacer(1, 5 * mm)]
    if isi["dasar_hukum"]:
        r += [Paragraph(escape(isi["dasar_hukum"]), G_RATA), Spacer(1, 2 * mm)]

    nama = _t(pmh["nama"])
    if pmh["atas_nama"]:
        nama += f" bertindak untuk dan atas nama <b>{escape(pmh['atas_nama'])}</b>"
    huruf = "abcdefghijklmnopqrstuvwxyz"
    baris = [
        ("1.", "Nama Pemohon", nama),
        ("2.", pmh["identitas"][0], _t(pmh["identitas"][1])),
        ("3.", "Alamat", _t(pmh["alamat"])),
        ("4.", "No. Telepon", _t(pmh["telepon"])),
        ("5.", "Email", _t(pmh["email"])),
        ("6.", "Jenis Kegiatan", _t(isi["kegiatan"])),
        ("7.", "Lokasi Kegiatan", ""),
    ]
    baris += [("", f"{SUB}{huruf[i]}. {escape(l)}", _t(v)) for i, (l, v) in enumerate(isi["lokasi"])]
    baris += [(f"{i}.", escape(l), _t(v)) for i, (l, v) in enumerate(isi["dimohon"], 8)]
    r.append(_tabel_data(baris))

    if isi["keputusan"] == Keputusan.SEBAGIAN:
        putusan = "<strike>disetujui seluruhnya</strike>/<b>dinyatakan disetujui sebagian</b>/<strike>ditolak seluruhnya</strike>"
    else:
        putusan = "<b>dinyatakan disetujui seluruhnya</b>/<strike>disetujui sebagian/ditolak seluruhnya</strike>"
    r += [Spacer(1, 3 * mm), Paragraph(f"{putusan} dengan ketentuan:", G_RATA), Spacer(1, 1 * mm)]

    syarat = [Paragraph(f"- {escape(b)}", G_ISI) for b in isi["persyaratan"]] or KOSONG
    baris = [(f"{i}.", escape(l), _t(v)) for i, (l, v) in enumerate(isi["ketentuan"], 1)]
    baris.append(("8.", "Persyaratan Pelaksanaan Kegiatan Pemanfaatan Ruang", syarat))
    baris.append(("9.", "Informasi Tambahan (dalam hal tersedia)", ""))
    baris += [("", f"{SUB}{huruf[i]}. {escape(l)}", _t(v))
              for i, (l, v) in enumerate(isi["informasi_tambahan"])]
    r.append(_tabel_data(baris))

    if isi["pertimbangan"]:
        r += [Spacer(1, 3 * mm), Paragraph("Dengan mempertimbangkan:", G_ISI), _daftar_bernomor(isi["pertimbangan"])]
    if isi["ketentuan_lainnya"]:
        r += [Spacer(1, 3 * mm), Paragraph("<b>Ketentuan Lainnya:</b>", G_ISI),
              _daftar_bernomor(isi["ketentuan_lainnya"])]
    r += [Spacer(1, 4 * mm), KeepTogether([
        Paragraph(f"Diterbitkan tanggal: {escape(isi['tanggal'])}", G_ISI), Spacer(1, 2 * mm),
        _blok_ttd(isi, qr, draf),
    ])]
    if isi["tembusan"]:
        r += [Spacer(1, 5 * mm), Paragraph("Tembusan Yth.:", G_KECIL),
              _daftar_bernomor(isi["tembusan"], gaya=G_KECIL)]

    # Lampiran I: peta dan peraturan zonasi ---------------------------------
    r += [PageBreak(), _kotak(_kepala_lampiran("I", isi) + [
        Spacer(1, 2 * mm),
        Paragraph(escape(" ".join(isi["judul"]).title()), G_TENGAH),
        Paragraph(escape(isi["nama_lampiran"]), G_TENGAH),
    ]), Spacer(1, 3 * mm)]
    if isi["pertimbangan_lampiran"]:
        r += [_kotak([
            Paragraph("PKKPR untuk Kegiatan Nonberusaha dinyatakan disetujui seluruhnya atau sebagian "
                      "dengan pertimbangan:", G_RATA),
            _daftar_bernomor(isi["pertimbangan_lampiran"], lebar=LEBAR - 16),
        ]), Spacer(1, 3 * mm)]
    peta = _gambar_peta(isi["peta"]) if isi["peta"] else None
    if peta is not None:
        r += [Paragraph("<b>Delineasi Peta KKPR</b>", G_TENGAH), Spacer(1, 1 * mm), peta]
    else:
        r.append(_kotak([Paragraph("<i>Peta delineasi belum dilampirkan.</i>", G_TENGAH)], padding=20))
    if isi["sumber_peta"]:
        r += [Spacer(1, 1 * mm), Paragraph(escape(isi["sumber_peta"]), G_KECIL_MIRING)]

    if isi["peraturan_zonasi"]:
        r += [CondPageBreak(60 * mm), Spacer(1, 4 * mm), _kotak([
            Paragraph("<b><u>Peraturan Zonasi</u></b>", G_TENGAH), Spacer(1, 2 * mm),
            Paragraph(escape(isi["peraturan_zonasi"]), G_RATA),
        ])]
    lain = []
    for i, (teks, sub) in enumerate(isi["keterangan_lain"], 1):
        lain.append(Paragraph(f"{i}. {escape(teks)}", G_RATA))
        lain += [Paragraph(f"&nbsp;&nbsp;&nbsp;&nbsp;{huruf[j]}. {escape(s)}", G_ISI) for j, s in enumerate(sub)]
    r += [Spacer(1, 3 * mm), _kotak([Paragraph("<b>Keterangan lain yang dianggap perlu:</b>", G_TENGAH),
                                     Spacer(1, 2 * mm), *lain])]
    r += [Spacer(1, 4 * mm), KeepTogether([_blok_ttd(isi, None, draf)])]

    # Lampiran II: tabel koordinat --------------------------------------------
    if isi["titik"]:
        tabel = Table(
            [["No.", "X", "Y"]] + [[f"{i}.", x, y] for i, (x, y) in enumerate(isi["titik"], 1)],
            colWidths=[14 * mm, 45 * mm, 45 * mm], repeatRows=1, hAlign="CENTER",
        )
        tabel.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.6, colors.black),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2f2f2")),
            ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ]))
        r += [PageBreak(), *_kepala_lampiran("II", isi), Spacer(1, 6 * mm), _kotak([
            Paragraph("Tabel Koordinat Geografis yang Disetujui (PKKPR di permukaan tanah)", G_TENGAH),
            Spacer(1, 3 * mm), tabel,
        ])]

    def kaki(kanvas, dok):
        kanvas.saveState()
        kanvas.setFont("Helvetica", 7.5)
        kanvas.setFillColor(colors.HexColor("#555555"))
        teks = f"{izin.nomor_izin} · halaman {dok.page}"
        if url_verifikasi:
            teks = f"Keaslian dokumen dapat diperiksa di {url_verifikasi} · " + teks
        kanvas.drawCentredString(A4[0] / 2, 9 * mm, teks)
        if draf:
            kanvas.setFont("Helvetica-Bold", 90)
            kanvas.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.12))
            kanvas.translate(A4[0] / 2, A4[1] / 2)
            kanvas.rotate(45)
            kanvas.drawCentredString(0, 0, "DRAF")
        kanvas.restoreState()

    keluaran = BytesIO()
    SimpleDocTemplate(
        keluaran, pagesize=A4, title=f"{' '.join(isi['judul'])} {izin.nomor_izin}",
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
    ).build(r, onFirstPage=kaki, onLaterPages=kaki)
    return keluaran.getvalue()
