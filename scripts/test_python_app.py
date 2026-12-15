"""Pengujian menyeluruh aplikasi Python FastAPI + HTML + 26 Tabel ERD + Gemini AI."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from fpdf import FPDF
from backend.database.models import (
    Base,
    DetailRekomendasi,
    DokumenCV,
    HasilEkstraksiCV,
    HasilEvaluasi,
    HasilPencocokan,
    NilaiEvaluasi,
    PersetujuanData,
    ProsesCV,
    TahapProsesCV,
    TemplateCV,
)
from backend.database.session import SessionLocal
from backend.main import app


def assert_ok(cond, msg):
    if not cond:
        raise AssertionError(f"GAGAL: {msg}")
    print(f"  [OK] {msg}")


with TestClient(app) as client:
    # 1. Health & jumlah tabel
    r = client.get("/api/health")
    assert_ok(r.status_code == 200 and r.json()["database"] is True, f"/api/health -> {r.json()}")
    assert_ok(len(Base.metadata.sorted_tables) == 28, f"Total tabel aktif: {len(Base.metadata.sorted_tables)} (26 ERD Original + 2 PRD)")

    # 2. Halaman publik
    for path in ["/", "/template", "/kebijakan-privasi", "/masuk", "/daftar", "/lupa-kata-sandi"]:
        res = client.get(path)
        assert_ok(res.status_code == 200, f"Public GET {path} -> 200")
    assert_ok("putribuble02@gmail.com" in client.get("/").text, "Support card tampil di Landing Page")
    assert_ok("Tipe Hak Akses" in client.get("/masuk").text, "3-tab Tipe Hak Akses tampil di /masuk")

    # 3. Proteksi role mismatch
    bad = client.post("/masuk", data={"email": "pelamar@cvision.test", "password": "Pelamar123", "expected_role": "super_admin"}, follow_redirects=False)
    assert_ok(bad.status_code == 403 and "tidak terdaftar sebagai Super Admin" in bad.text, "Pelamar ditolak di tab Super Admin")

    # 4. Login Super Admin & akses semua menu
    sa_login = client.post("/masuk", data={"email": "superadmin@cvision.test", "password": "SuperAdmin123", "expected_role": "super_admin"}, follow_redirects=False)
    assert_ok(sa_login.status_code == 303 and sa_login.headers["location"] == "/superadmin", "Login Super Admin -> /superadmin")
    for path in ["/superadmin", "/superadmin/verifikasi", "/superadmin/perusahaan", "/superadmin/admin", "/superadmin/pelamar", "/superadmin/template", "/superadmin/log"]:
        assert_ok(client.get(path).status_code == 200, f"Super Admin GET {path} -> 200")
    client.post("/keluar")

    # 5. Login Admin & isolasi
    adm = client.post("/masuk", data={"email": "admin@cvision.test", "password": "Admin12345", "expected_role": "admin"}, follow_redirects=False)
    assert_ok(adm.status_code == 303 and adm.headers["location"] == "/admin", "Login Admin -> /admin")
    assert_ok(client.get("/superadmin", follow_redirects=False).status_code == 303, "Admin diblokir dari /superadmin")
    client.post("/keluar")

    # 6. Login Pelamar, unduh template DOCX/PDF, & unggah CV ke Gemini AI
    pel = client.post("/masuk", data={"email": "pelamar@cvision.test", "password": "Pelamar123", "expected_role": "pelamar"}, follow_redirects=False)
    assert_ok(pel.status_code == 303 and pel.headers["location"] == "/dashboard", "Login Pelamar -> /dashboard")
    for path in ["/dashboard", "/unggah-cv", "/riwayat", "/bandingkan", "/favorit", "/template-pelamar", "/profil"]:
        assert_ok(client.get(path).status_code == 200, f"Pelamar GET {path} -> 200")

    db = SessionLocal()
    tpl = db.query(TemplateCV).filter_by(aktif=True).first()
    d_docx = client.get(f"/api/template/{tpl.id_template}?format=docx")
    d_pdf = client.get(f"/api/template/{tpl.id_template}?format=pdf")
    assert_ok(d_docx.status_code == 200 and d_docx.content[:2] == b"PK", f"Unduh template DOCX valid ({len(d_docx.content)} bytes)")
    assert_ok(d_pdf.status_code == 200 and d_pdf.content[:5] == b"%PDF-", f"Unduh template PDF valid ({len(d_pdf.content)} bytes)")

    # Buat CV PDF fiktif & unggah ke /api/analisis (live Gemini)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in [
        "RANI PUTRI - FRONTEND & PYTHON DEVELOPER (DATA UJI FIKTIF)",
        "Email: rani@contoh.example | Jakarta | 2 Tahun Pengalaman",
        "RINGKASAN: Pengembang web fokus pada HTML, CSS, JavaScript, React, dan Python FastAPI.",
        "PENGALAMAN KERJA: Frontend Developer di PT Web Fiktif (2024 - 2026) - Meningkatkan performa web 35%.",
        "PENDIDIKAN: S1 Teknik Informatika - Universitas Nusantara Fiktif (2020 - 2024), IPK 3.78",
        "KETERAMPILAN: HTML, CSS, JavaScript, React, TypeScript, Python, FastAPI, SQL, Git",
    ]:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")
    cv_bytes = bytes(pdf.output())

    up = client.post("/api/analisis", files={"cv": ("CV_Rani_Python_Uji.pdf", cv_bytes, "application/pdf")}, data={"consent": "on"})
    assert_ok(up.status_code == 200 and "id" in up.json(), f"Unggah CV + Gemini AI -> {up.status_code} {up.json()}")
    pid = up.json()["id"]

    page_res = client.get(f"/analisis/{pid}")
    assert_ok(page_res.status_code == 200 and "Nusantara Digital Labs" in page_res.text, "Halaman hasil analisis & rekomendasi tampil (200 OK)")

    # Verifikasi data benar-benar masuk ke tabel-tabel ERD original
    assert_ok(db.query(PersetujuanData).count() >= 1, "Tabel persetujuan_data terisi")
    assert_ok(db.query(DokumenCV).count() >= 1, "Tabel dokumen_cv terisi")
    assert_ok(db.query(ProsesCV).count() >= 1, "Tabel proses_cv terisi")
    assert_ok(db.query(TahapProsesCV).count() >= 3, "Tabel tahap_proses_cv terisi")
    assert_ok(db.query(HasilEvaluasi).count() >= 1, "Tabel hasil_evaluasi terisi")
    assert_ok(db.query(NilaiEvaluasi).count() >= 4, "Tabel nilai_evaluasi (4 kriteria rubrik) terisi")
    assert_ok(db.query(HasilEkstraksiCV).count() >= 1, "Tabel hasil_ekstraksi_cv terisi")
    assert_ok(db.query(HasilPencocokan).count() >= 1, "Tabel hasil_pencocokan terisi")
    assert_ok(db.query(DetailRekomendasi).count() >= 1, "Tabel detail_rekomendasi terisi")
    db.close()

print("\nALL PYTHON + HTML + 26-TABLE ERD + GEMINI TESTS PASSED!")
