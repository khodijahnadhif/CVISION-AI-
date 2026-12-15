import io
import re
from typing import Optional
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor
from fpdf import FPDF
from pypdf import PdfReader

MAX_CV_BYTES = 5 * 1024 * 1024


def detect_cv_kind(data: bytes, filename: str) -> Optional[str]:
    lower = (filename or "").lower()
    if lower.endswith(".pdf") and data[:5] == b"%PDF-":
        return "pdf"
    if lower.endswith(".docx") and data[:2] == b"PK":
        return "docx"
    return None


def extract_cv_text(data: bytes, kind: str) -> str:
    if kind == "pdf":
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    else:
        doc = Document(io.BytesIO(data))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_txt = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                if row_txt:
                    parts.append(row_txt)
        text = "\n".join(parts)
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


SECTIONS = [
    ("RINGKASAN PROFIL", ["Tulis 2-3 kalimat: posisi yang dituju, tahun pengalaman, dan keahlian utama Anda."]),
    ("PENGALAMAN KERJA", [
        "Jabatan - Nama Perusahaan | Bulan Tahun - Bulan Tahun",
        "- Kata kerja aktif + tindakan + hasil terukur (mis. meningkatkan efisiensi 25%).",
        "- Tambahkan 2-4 poin pencapaian paling relevan.",
    ]),
    ("PENDIDIKAN", ["Gelar, Program Studi - Nama Institusi | Tahun Lulus", "IPK (opsional) dan prestasi relevan."]),
    ("KETERAMPILAN", ["Keterampilan teknis: Python, SQL, HTML, CSS, JavaScript", "Keterampilan nonteknis: Komunikasi, Kolaborasi Tim"]),
    ("PROYEK / SERTIFIKASI", ["Nama proyek atau sertifikat - penyelenggara, tahun, dan dampak singkat."]),
]

ACCENTS = {
    "klasik": (66, 25, 32),
    "modern": (92, 105, 163),
    "ringkas": (41, 38, 38),
    "kreatif": (86, 154, 21),
}


def build_template_docx(nama: str, gaya: str) -> bytes:
    r, g, b = ACCENTS.get(gaya, ACCENTS["klasik"])
    doc = Document()
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER if gaya == "klasik" else WD_ALIGN_PARAGRAPH.LEFT
    run = title.add_run("NAMA LENGKAP ANDA")
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(r, g, b)

    sub = doc.add_paragraph()
    sub.alignment = title.alignment
    srun = sub.add_run("Posisi yang Dituju | email@contoh.com | 08xx-xxxx-xxxx | Kota | linkedin.com/in/anda")
    srun.font.size = Pt(10)
    srun.font.color.rgb = RGBColor(85, 82, 82)

    for heading, lines in SECTIONS:
        h = doc.add_paragraph()
        hrun = h.add_run(heading)
        hrun.bold = True
        hrun.font.size = Pt(12)
        hrun.font.color.rgb = RGBColor(r, g, b)
        for line in lines:
            p = doc.add_paragraph(line)
            p.paragraph_format.space_after = Pt(3)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_template_pdf(nama: str, gaya: str) -> bytes:
    r, g, b = ACCENTS.get(gaya, ACCENTS["klasik"])
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(r, g, b)
    align = "C" if gaya == "klasik" else "L"
    pdf.cell(0, 10, "NAMA LENGKAP ANDA", new_x="LMARGIN", new_y="NEXT", align=align)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(85, 82, 82)
    pdf.cell(0, 6, "Posisi yang Dituju | email@contoh.com | 08xx-xxxx-xxxx | Kota", new_x="LMARGIN", new_y="NEXT", align=align)
    pdf.ln(4)

    for heading, lines in SECTIONS:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(r, g, b)
        pdf.cell(0, 7, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(r, g, b)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(41, 38, 38)
        for line in lines:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    return bytes(pdf.output())
