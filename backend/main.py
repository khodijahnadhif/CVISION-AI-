import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from backend.config import BASE_DIR, GEMINI_API_KEY, GEMINI_MODEL, MAX_ANALYSES_PER_DAY, SUPPORT_EMAIL
from backend.database.models import (
    DetailPreferensi,
    DetailRekomendasi,
    DokumenCV,
    EkstraksiKeterampilan,
    HasilEkstraksiCV,
    HasilEvaluasi,
    HasilPencocokan,
    Keterampilan,
    KriteriaEvaluasi,
    LogAktivitas,
    Lowongan,
    LowonganKeterampilan,
    NilaiEvaluasi,
    Pengguna,
    PermintaanPenghapusanAkun,
    PersetujuanData,
    Perusahaan,
    PerusahaanFavorit,
    PreferensiPelamar,
    ProfilPelamar,
    ProsesCV,
    RiwayatSinkronisasi,
    SumberApiLowongan,
    TemplateCV,
    VersiRubrik,
)
from backend.database.seed import get_or_create_skill, seed_database
from backend.database.session import SessionLocal, get_db, init_db
from backend.services.auth import (
    COOKIE_NAME,
    MAX_AGE,
    create_session_token,
    get_current_user,
    hash_password,
    home_for_role,
    log_activity,
    verify_password,
)
from backend.services.cv_files import build_template_docx, build_template_pdf
from backend.services.cv_pipeline import UserError, get_user_preferences, process_cv_upload, remaining_daily_quota
from backend.services.gemini_ai import AiError, compare_cv_job_gemini

app = FastAPI(title="CVision AI (Python + HTML)")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "frontend" / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "frontend" / "templates"))


def _fmt_date(dt: Optional[datetime]) -> str:
    if not dt:
        return "-"
    return dt.strftime("%d %b %Y")


def _fmt_dt(dt: Optional[datetime]) -> str:
    if not dt:
        return "-"
    return dt.strftime("%d %b %Y, %H:%M")


templates.env.filters["fmt_date"] = _fmt_date
templates.env.filters["fmt_dt"] = _fmt_dt
templates.env.filters["from_json"] = lambda s: json.loads(s) if s else []
templates.env.globals["SUPPORT_EMAIL"] = SUPPORT_EMAIL


@app.on_event("startup")
def on_startup():
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


def _ctx(request: Request, user: Optional[Pengguna], **extra):
    return {"request": request, "user": user, "home_url": home_for_role(user.peran) if user else None, **extra}


def _require_role(request: Request, db: Session, *roles: str):
    user = get_current_user(request, db)
    if not user:
        return None, RedirectResponse("/masuk", status_code=303)
    if user.peran not in roles:
        return None, RedirectResponse(home_for_role(user.peran), status_code=303)
    return user, None


# ── API HEALTH ───────────────────────────────────────────────────────────────
@app.get("/api/health")
def api_health(db: Session = Depends(get_db)):
    ok = False
    try:
        db.execute(text("SELECT 1"))
        ok = True
    except Exception:
        ok = False
    return JSONResponse(
        {
            "status": "ok" if ok else "error",
            "stack": "Python FastAPI + HTML + 26 Tabel ERD Original",
            "database": ok,
            "gemini": bool(GEMINI_API_KEY),
            "model": GEMINI_MODEL,
        },
        status_code=200 if ok else 503,
    )


# ── PUBLIK ───────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
def landing(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    companies = (
        db.query(Perusahaan)
        .join(Lowongan, Perusahaan.id_perusahaan == Lowongan.id_perusahaan)
        .filter(Perusahaan.status_verifikasi == "aktif", Lowongan.status_lowongan == "terbuka")
        .distinct()
        .limit(15)
        .all()
    )
    tpls = db.query(TemplateCV).filter_by(aktif=True).order_by(TemplateCV.nama).limit(3).all()
    skills = [s.nama_keterampilan for s in db.query(Keterampilan).limit(16).all()]
    if len(skills) < 8:
        skills += ["Python", "HTML", "CSS", "JavaScript", "SQL", "React", "Figma", "Data Analysis"]
    return templates.TemplateResponse(request, "landing.html", _ctx(request, user, companies=companies, tpls=tpls, skills=list(dict.fromkeys(skills))))


@app.get("/template", response_class=HTMLResponse)
def public_templates(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    tpls = db.query(TemplateCV).filter_by(aktif=True).order_by(TemplateCV.nama).all()
    return templates.TemplateResponse(request, "templates_gallery.html", _ctx(request, user, tpls=tpls, can_download=bool(user and user.peran == "pelamar"), is_dash=False))


@app.get("/kebijakan-privasi", response_class=HTMLResponse)
def privacy(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "privasi.html", _ctx(request, get_current_user(request, db)))


# ── AUTENTIKASI (3 TAB HAK AKSES) ────────────────────────────────────────────
@app.get("/masuk", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return RedirectResponse(home_for_role(user.peran), status_code=303)
    return templates.TemplateResponse(request, "masuk.html", _ctx(request, None, error=None, selected_role="pelamar", email=""))


@app.post("/masuk", response_class=HTMLResponse)
def login_post(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    expected_role: str = Form("pelamar"),
    db: Session = Depends(get_db),
):
    clean_email = email.strip().lower()
    user = db.query(Pengguna).filter_by(email=clean_email).first()
    if not user or not verify_password(password, user.kata_sandi_hash):
        return templates.TemplateResponse(request, "masuk.html", _ctx(request, None, error="Email atau kata sandi salah.", selected_role=expected_role, email=email), status_code=400)
    if user.status_akun != "aktif":
        return templates.TemplateResponse(request, "masuk.html", _ctx(request, None, error="Akun Anda dinonaktifkan. Hubungi dukungan kami.", selected_role=expected_role, email=email), status_code=403)
    if expected_role in ("pelamar", "admin", "super_admin") and user.peran != expected_role:
        label = {"pelamar": "Pelamar", "admin": "Admin", "super_admin": "Super Admin"}[expected_role]
        return templates.TemplateResponse(request, "masuk.html", _ctx(request, None, error=f"Akun ini tidak terdaftar sebagai {label}. Pilih tab tipe hak akses yang sesuai.", selected_role=expected_role, email=email), status_code=403)

    log_activity(db, user.id_pengguna, "LOGIN", "pengguna", user.id_pengguna, f"Masuk sebagai {user.peran}", alamat_ip=request.client.host if request.client else "")
    target = home_for_role(user.peran)
    if user.peran == "pelamar" and not get_user_preferences(db, user.id_pengguna)["complete"]:
        target = "/onboarding"
    resp = RedirectResponse(target, status_code=303)
    resp.set_cookie(COOKIE_NAME, create_session_token(user.id_pengguna, user.peran), httponly=True, samesite="lax", max_age=MAX_AGE)
    return resp


@app.get("/daftar", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return RedirectResponse(home_for_role(user.peran), status_code=303)
    return templates.TemplateResponse(request, "daftar.html", _ctx(request, None, error=None))


@app.post("/daftar", response_class=HTMLResponse)
def register_post(
    request: Request,
    nama: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    clean_email = email.strip().lower()
    if len(nama.strip()) < 2:
        return templates.TemplateResponse(request, "daftar.html", _ctx(request, None, error="Nama minimal 2 karakter."), status_code=400)
    if len(password) < 8 or not any(c.isdigit() for c in password) or not any(c.isalpha() for c in password):
        return templates.TemplateResponse(request, "daftar.html", _ctx(request, None, error="Kata sandi minimal 8 karakter, kombinasi huruf dan angka."), status_code=400)
    if db.query(Pengguna).filter_by(email=clean_email).first():
        return templates.TemplateResponse(request, "daftar.html", _ctx(request, None, error="Email sudah terdaftar."), status_code=400)

    u = Pengguna(nama_lengkap=nama.strip(), email=clean_email, kata_sandi_hash=hash_password(password), peran="pelamar", status_akun="aktif")
    db.add(u)
    db.flush()
    db.add(PersetujuanData(id_pengguna=u.id_pengguna, jenis_persetujuan="kebijakan_privasi", versi_kebijakan="1.0", status_persetujuan="disetujui"))
    db.commit()
    log_activity(db, u.id_pengguna, "DAFTAR_AKUN", "pengguna", u.id_pengguna, clean_email)

    resp = RedirectResponse("/onboarding", status_code=303)
    resp.set_cookie(COOKIE_NAME, create_session_token(u.id_pengguna, u.peran), httponly=True, samesite="lax", max_age=MAX_AGE)
    return resp


@app.get("/lupa-kata-sandi", response_class=HTMLResponse)
def forgot_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "lupa_sandi.html", _ctx(request, get_current_user(request, db), sent=False))


@app.post("/lupa-kata-sandi", response_class=HTMLResponse)
def forgot_post(request: Request, email: str = Form(...), db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "lupa_sandi.html", _ctx(request, get_current_user(request, db), sent=True))


@app.post("/keluar")
def logout():
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


# ── PELAMAR ──────────────────────────────────────────────────────────────────
@app.get("/onboarding", response_class=HTMLResponse)
def onboarding_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    return templates.TemplateResponse(request, "onboarding.html", _ctx(request, u, prefs=get_user_preferences(db, u.id_pengguna)))


@app.post("/onboarding")
def onboarding_post(
    request: Request,
    posisi_minat: str = Form(...),
    lokasi: str = Form(...),
    pengalaman: str = Form(...),
    db: Session = Depends(get_db),
):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    prof = db.query(ProfilPelamar).filter_by(id_pengguna=u.id_pengguna).first()
    if not prof:
        prof = ProfilPelamar(id_pengguna=u.id_pengguna, kota_domisili=lokasi.strip(), pengalaman_kerja=pengalaman)
        db.add(prof)
    else:
        prof.kota_domisili = lokasi.strip()
        prof.pengalaman_kerja = pengalaman

    pref = db.query(PreferensiPelamar).filter_by(id_pengguna=u.id_pengguna).first()
    if not pref:
        pref = PreferensiPelamar(id_pengguna=u.id_pengguna)
        db.add(pref)
        db.flush()
    db.query(DetailPreferensi).filter_by(id_preferensi=pref.id_preferensi).delete()
    for k, v in [("posisi_minat", posisi_minat.strip()), ("lokasi", lokasi.strip()), ("pengalaman", pengalaman)]:
        db.add(DetailPreferensi(id_preferensi=pref.id_preferensi, jenis_preferensi=k, nilai_preferensi=v))
    db.commit()
    return RedirectResponse("/unggah-cv", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_pelamar(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    prefs = get_user_preferences(db, u.id_pengguna)
    if not prefs["complete"]:
        return RedirectResponse("/onboarding", status_code=303)
    proses_list = (
        db.query(ProsesCV)
        .join(DokumenCV, ProsesCV.id_dokumen_cv == DokumenCV.id_dokumen_cv)
        .filter(DokumenCV.id_pengguna == u.id_pengguna, ProsesCV.status_proses == "selesai")
        .order_by(ProsesCV.waktu_mulai.desc())
        .all()
    )
    return templates.TemplateResponse(request, 
        "pelamar_dashboard.html", _ctx(request, u, prefs=prefs, proses_list=proses_list, left=remaining_daily_quota(db, u.id_pengguna), max_day=MAX_ANALYSES_PER_DAY),
    )


@app.get("/unggah-cv", response_class=HTMLResponse)
def upload_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    return templates.TemplateResponse(request, 
        "pelamar_unggah.html", _ctx(request, u, left=remaining_daily_quota(db, u.id_pengguna), has_gemini=bool(GEMINI_API_KEY)),
    )


@app.post("/api/analisis")
async def api_analisis(request: Request, cv: UploadFile = File(...), consent: str = Form(""), db: Session = Depends(get_db)):
    u = get_current_user(request, db)
    if not u or u.peran != "pelamar":
        return JSONResponse({"error": "Tidak berwenang."}, status_code=401)
    if consent != "on":
        return JSONResponse({"error": "Anda wajib menyetujui pemrosesan CV oleh AI."}, status_code=400)
    raw = await cv.read()
    try:
        proses_id = process_cv_upload(db, u, cv.filename or "cv.pdf", raw, ip=request.client.host if request.client else "")
        return JSONResponse({"id": proses_id})
    except UserError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except AiError as e:
        return JSONResponse({"error": e.message, "code": e.code}, status_code=429 if e.code == "QUOTA" else 502)


@app.get("/analisis/{proses_id}", response_class=HTMLResponse)
def analisis_detail(proses_id: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    proses = (
        db.query(ProsesCV)
        .join(DokumenCV, ProsesCV.id_dokumen_cv == DokumenCV.id_dokumen_cv)
        .filter(ProsesCV.id_proses_cv == proses_id, DokumenCV.id_pengguna == u.id_pengguna)
        .first()
    )
    if not proses or not proses.hasil_evaluasi:
        return RedirectResponse("/riwayat", status_code=303)

    # Aturan bisnis #4: filter ulang status perusahaan 'aktif' & lowongan 'terbuka'
    recs = []
    if proses.hasil_pencocokan:
        recs = (
            db.query(DetailRekomendasi)
            .join(Lowongan, DetailRekomendasi.id_lowongan == Lowongan.id_lowongan)
            .join(Perusahaan, Lowongan.id_perusahaan == Perusahaan.id_perusahaan)
            .filter(
                DetailRekomendasi.id_hasil_pencocokan == proses.hasil_pencocokan.id_hasil_pencocokan,
                Perusahaan.status_verifikasi == "aktif",
                Lowongan.status_lowongan == "terbuka",
            )
            .order_by(DetailRekomendasi.skor_kecocokan.desc())
            .all()
        )
    fav_ids = {f.id_perusahaan for f in db.query(PerusahaanFavorit).filter_by(id_pengguna=u.id_pengguna).all()}
    return templates.TemplateResponse(request, "pelamar_analisis.html", _ctx(request, u, proses=proses, recs=recs, fav_ids=fav_ids))


@app.get("/riwayat", response_class=HTMLResponse)
def riwayat_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    proses_list = (
        db.query(ProsesCV)
        .join(DokumenCV, ProsesCV.id_dokumen_cv == DokumenCV.id_dokumen_cv)
        .filter(DokumenCV.id_pengguna == u.id_pengguna, ProsesCV.status_proses == "selesai")
        .order_by(ProsesCV.waktu_mulai.desc())
        .all()
    )
    return templates.TemplateResponse(request, "pelamar_riwayat.html", _ctx(request, u, proses_list=proses_list))


@app.get("/bandingkan", response_class=HTMLResponse)
def compare_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    cvs = db.query(DokumenCV).filter_by(id_pengguna=u.id_pengguna).order_by(DokumenCV.tanggal_unggah.desc()).all()
    return templates.TemplateResponse(request, "pelamar_bandingkan.html", _ctx(request, u, cvs=cvs, result=None, error=None))


@app.post("/bandingkan", response_class=HTMLResponse)
def compare_post(request: Request, cv_id: str = Form(...), job_text: str = Form(...), db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    cvs = db.query(DokumenCV).filter_by(id_pengguna=u.id_pengguna).order_by(DokumenCV.tanggal_unggah.desc()).all()
    doc = db.query(DokumenCV).filter_by(id_dokumen_cv=cv_id, id_pengguna=u.id_pengguna).first()
    if not doc or len(job_text.strip()) < 30:
        return templates.TemplateResponse(request, "pelamar_bandingkan.html", _ctx(request, u, cvs=cvs, result=None, error="Pilih CV dan tempel deskripsi lowongan minimal 30 karakter."))
    try:
        res = compare_cv_job_gemini(doc.teks_ekstrak, job_text.strip())
        return templates.TemplateResponse(request, "pelamar_bandingkan.html", _ctx(request, u, cvs=cvs, result=res, error=None))
    except AiError as e:
        return templates.TemplateResponse(request, "pelamar_bandingkan.html", _ctx(request, u, cvs=cvs, result=None, error=e.message))


@app.post("/favorit/{company_id}")
def toggle_favorite(company_id: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    ex = db.query(PerusahaanFavorit).filter_by(id_pengguna=u.id_pengguna, id_perusahaan=company_id).first()
    if ex:
        db.delete(ex)
    else:
        co = db.query(Perusahaan).filter_by(id_perusahaan=company_id, status_verifikasi="aktif").first()
        if co:
            db.add(PerusahaanFavorit(id_pengguna=u.id_pengguna, id_perusahaan=company_id))
    db.commit()
    return RedirectResponse(request.headers.get("referer") or "/favorit", status_code=303)


@app.get("/favorit", response_class=HTMLResponse)
def favorit_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    saved = db.query(PerusahaanFavorit).filter_by(id_pengguna=u.id_pengguna).all()
    return templates.TemplateResponse(request, "pelamar_favorit.html", _ctx(request, u, saved=saved))


@app.get("/template-pelamar", response_class=HTMLResponse)
def pelamar_templates(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    tpls = db.query(TemplateCV).filter_by(aktif=True).order_by(TemplateCV.nama).all()
    return templates.TemplateResponse(request, "templates_gallery.html", _ctx(request, u, tpls=tpls, can_download=True, is_dash=True))


@app.get("/api/template/{tpl_id}")
def download_template(tpl_id: str, format: str = "docx", request: Request = None, db: Session = Depends(get_db)):
    u = get_current_user(request, db)
    if not u or u.peran != "pelamar":
        return JSONResponse({"error": "Masuk sebagai pelamar untuk mengunduh."}, status_code=401)
    t = db.query(TemplateCV).filter_by(id_template=tpl_id, aktif=True).first()
    if not t:
        return JSONResponse({"error": "Template tidak ditemukan."}, status_code=404)
    if format == "pdf":
        data = build_template_pdf(t.nama, t.gaya)
        media = "application/pdf"
        ext = "pdf"
    else:
        data = build_template_docx(t.nama, t.gaya)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ext = "docx"
    safe_name = "".join(c if c.isalnum() else "-" for c in t.nama.lower()).strip("-")
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{safe_name}.{ext}"'})


@app.get("/profil", response_class=HTMLResponse)
def profil_page(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    cvs = db.query(DokumenCV).filter_by(id_pengguna=u.id_pengguna).order_by(DokumenCV.tanggal_unggah.desc()).all()
    return templates.TemplateResponse(request, "pelamar_profil.html", _ctx(request, u, prefs=get_user_preferences(db, u.id_pengguna), cvs=cvs, saved_msg=request.query_params.get("ok")))


@app.post("/profil")
def profil_post(
    request: Request,
    nama: str = Form(...),
    posisi_minat: str = Form(...),
    lokasi: str = Form(...),
    pengalaman: str = Form(...),
    universitas: str = Form(""),
    program_studi: str = Form(""),
    ipk: str = Form(""),
    status_kerja: str = Form("Siap Bekerja"),
    db: Session = Depends(get_db),
):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    u.nama_lengkap = nama.strip()
    if u.profil:
        u.profil.kota_domisili = lokasi.strip()
        u.profil.pengalaman_kerja = pengalaman
        u.profil.universitas = universitas.strip()
        u.profil.program_studi = program_studi.strip()
        u.profil.ipk = ipk.strip()
        u.profil.status_kerja = status_kerja.strip()
    pref = db.query(PreferensiPelamar).filter_by(id_pengguna=u.id_pengguna).first()
    if pref:
        db.query(DetailPreferensi).filter_by(id_preferensi=pref.id_preferensi).delete()
        for k, v in [("posisi_minat", posisi_minat.strip()), ("lokasi", lokasi.strip()), ("pengalaman", pengalaman)]:
            db.add(DetailPreferensi(id_preferensi=pref.id_preferensi, jenis_preferensi=k, nilai_preferensi=v))
    db.commit()
    return RedirectResponse("/profil?ok=1", status_code=303)


@app.post("/profil/hapus-cv/{cv_id}")
def delete_cv(cv_id: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    doc = db.query(DokumenCV).filter_by(id_dokumen_cv=cv_id, id_pengguna=u.id_pengguna).first()
    if doc:
        try:
            Path(doc.path_penyimpanan).unlink(missing_ok=True)
        except Exception:
            pass
        nama = doc.nama_file_asli
        db.delete(doc)
        db.commit()
        log_activity(db, u.id_pengguna, "HAPUS_CV", "dokumen_cv", cv_id, nama)
    return RedirectResponse("/profil", status_code=303)


@app.post("/profil/hapus-akun")
def delete_account(request: Request, konfirmasi: str = Form(""), db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "pelamar")
    if redir:
        return redir
    if konfirmasi.strip() != "HAPUS":
        return RedirectResponse("/profil", status_code=303)
    db.add(PermintaanPenghapusanAkun(id_pengguna=None, alasan_penghapusan="Penghapusan mandiri oleh pelamar", status_permintaan="selesai", tanggal_diproses=datetime.now(timezone.utc)))
    for doc in db.query(DokumenCV).filter_by(id_pengguna=u.id_pengguna).all():
        try:
            Path(doc.path_penyimpanan).unlink(missing_ok=True)
        except Exception:
            pass
    db.delete(u)
    db.commit()
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


# ── ADMIN & SUPER ADMIN ──────────────────────────────────────────────────────
@app.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "admin")
    if redir:
        return redir
    stats = {
        "aktif": db.query(Perusahaan).filter_by(status_verifikasi="aktif").count(),
        "menunggu": db.query(Perusahaan).filter_by(status_verifikasi="menunggu").count(),
        "lowongan": db.query(Lowongan).filter_by(status_lowongan="terbuka").count(),
        "template": db.query(TemplateCV).filter_by(aktif=True).count(),
    }
    rejected = db.query(Perusahaan).filter_by(status_verifikasi="ditolak").all()
    return templates.TemplateResponse(request, "admin_home.html", _ctx(request, u, stats=stats, rejected=rejected))


@app.get("/admin/perusahaan", response_class=HTMLResponse)
@app.get("/superadmin/perusahaan", response_class=HTMLResponse)
def manage_companies(request: Request, db: Session = Depends(get_db)):
    is_super = request.url.path.startswith("/superadmin")
    u, redir = _require_role(request, db, "super_admin" if is_super else "admin")
    if redir:
        return redir
    companies = db.query(Perusahaan).order_by(Perusahaan.status_verifikasi, Perusahaan.nama_perusahaan).all()
    return templates.TemplateResponse(request, "manage_companies.html", _ctx(request, u, companies=companies, is_super=is_super))


@app.post("/kelola/perusahaan")
def save_company(
    request: Request,
    id_perusahaan: str = Form(""),
    nama_perusahaan: str = Form(...),
    bidang_industri: str = Form(...),
    lokasi: str = Form(...),
    situs_web: str = Form(...),
    deskripsi: str = Form(...),
    db: Session = Depends(get_db),
):
    u, redir = _require_role(request, db, "admin", "super_admin")
    if redir:
        return redir
    is_super = u.peran == "super_admin"
    if not id_perusahaan:
        co = Perusahaan(
            nama_perusahaan=nama_perusahaan.strip(),
            bidang_industri=bidang_industri.strip(),
            lokasi=lokasi.strip(),
            situs_web=situs_web.strip(),
            deskripsi=deskripsi.strip(),
            status_verifikasi="aktif" if is_super else "menunggu",
            dibuat_oleh=u.id_pengguna,
            diverifikasi_oleh=u.id_pengguna if is_super else None,
        )
        db.add(co)
        db.commit()
        log_activity(db, u.id_pengguna, "TAMBAH_PERUSAHAAN", "perusahaan", co.id_perusahaan, f"{co.nama_perusahaan} ({co.status_verifikasi})")
    else:
        co = db.query(Perusahaan).filter_by(id_perusahaan=id_perusahaan).first()
        if co:
            changed_imp = (co.nama_perusahaan != nama_perusahaan.strip() or co.situs_web != situs_web.strip() or co.bidang_industri != bidang_industri.strip())
            co.nama_perusahaan = nama_perusahaan.strip()
            co.bidang_industri = bidang_industri.strip()
            co.lokasi = lokasi.strip()
            co.situs_web = situs_web.strip()
            co.deskripsi = deskripsi.strip()
            if not is_super and (co.status_verifikasi == "ditolak" or (changed_imp and co.status_verifikasi == "aktif")):
                co.status_verifikasi = "menunggu"
                co.alasan_status = None
            db.commit()
            log_activity(db, u.id_pengguna, "UBAH_PERUSAHAAN", "perusahaan", co.id_perusahaan, co.nama_perusahaan)
    return RedirectResponse("/superadmin/perusahaan" if is_super else "/admin/perusahaan", status_code=303)


@app.post("/kelola/lowongan")
def save_job(
    request: Request,
    id_perusahaan: str = Form(...),
    judul_posisi: str = Form(...),
    lokasi: str = Form(...),
    pengalaman_minimal: int = Form(0),
    deskripsi_pekerjaan: str = Form(...),
    skills: str = Form(""),
    db: Session = Depends(get_db),
):
    u, redir = _require_role(request, db, "admin", "super_admin")
    if redir:
        return redir
    job = Lowongan(
        id_perusahaan=id_perusahaan,
        judul_posisi=judul_posisi.strip(),
        lokasi=lokasi.strip(),
        pengalaman_minimal=max(0, pengalaman_minimal),
        deskripsi_pekerjaan=deskripsi_pekerjaan.strip(),
        status_lowongan="terbuka",
    )
    db.add(job)
    db.flush()
    for s in [x.strip() for x in skills.split(",") if x.strip()][:15]:
        sk = get_or_create_skill(db, s)
        db.add(LowonganKeterampilan(id_lowongan=job.id_lowongan, id_keterampilan=sk.id_keterampilan))
    db.commit()
    log_activity(db, u.id_pengguna, "TAMBAH_LOWONGAN", "lowongan", job.id_lowongan, job.judul_posisi)
    return RedirectResponse("/superadmin/perusahaan" if u.peran == "super_admin" else "/admin/perusahaan", status_code=303)


@app.post("/superadmin/perusahaan/status")
def set_company_status(
    request: Request,
    id_perusahaan: str = Form(...),
    to_status: str = Form(...),
    alasan: str = Form(""),
    db: Session = Depends(get_db),
):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    co = db.query(Perusahaan).filter_by(id_perusahaan=id_perusahaan).first()
    if co:
        allowed = {"menunggu": ["aktif", "ditolak"], "aktif": ["ditangguhkan"], "ditangguhkan": ["aktif"], "ditolak": []}
        if to_status in allowed.get(co.status_verifikasi, []):
            if to_status in ("ditolak", "ditangguhkan") and len(alasan.strip()) < 5:
                return RedirectResponse(request.headers.get("referer") or "/superadmin/verifikasi", status_code=303)
            old_status = co.status_verifikasi
            co.status_verifikasi = to_status
            co.alasan_status = alasan.strip() if to_status in ("ditolak", "ditangguhkan") else None
            co.diverifikasi_oleh = u.id_pengguna
            db.commit()
            log_activity(db, u.id_pengguna, f"PERUSAHAAN_{to_status.upper()}", "perusahaan", co.id_perusahaan, co.nama_perusahaan, nilai_sebelum=old_status, nilai_sesudah=to_status)
    return RedirectResponse(request.headers.get("referer") or "/superadmin/verifikasi", status_code=303)


@app.get("/admin/template", response_class=HTMLResponse)
@app.get("/superadmin/template", response_class=HTMLResponse)
def manage_templates(request: Request, db: Session = Depends(get_db)):
    is_super = request.url.path.startswith("/superadmin")
    u, redir = _require_role(request, db, "super_admin" if is_super else "admin")
    if redir:
        return redir
    tpls = db.query(TemplateCV).order_by(TemplateCV.nama).all()
    return templates.TemplateResponse(request, "manage_templates.html", _ctx(request, u, tpls=tpls, is_super=is_super))


@app.post("/kelola/template")
def save_template(request: Request, nama: str = Form(...), kategori: str = Form(...), gaya: str = Form("klasik"), deskripsi: str = Form(""), db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "admin", "super_admin")
    if redir:
        return redir
    t = TemplateCV(nama=nama.strip(), kategori=kategori.strip(), gaya=gaya, deskripsi=deskripsi.strip(), aktif=True)
    db.add(t)
    db.commit()
    log_activity(db, u.id_pengguna, "TAMBAH_TEMPLATE", "template_cv", t.id_template, t.nama)
    return RedirectResponse("/superadmin/template" if u.peran == "super_admin" else "/admin/template", status_code=303)


@app.post("/kelola/template/{tpl_id}/toggle")
def toggle_template(tpl_id: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "admin", "super_admin")
    if redir:
        return redir
    t = db.query(TemplateCV).filter_by(id_template=tpl_id).first()
    if t:
        t.aktif = not t.aktif
        db.commit()
    return RedirectResponse("/superadmin/template" if u.peran == "super_admin" else "/admin/template", status_code=303)


@app.get("/superadmin", response_class=HTMLResponse)
def superadmin_home(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    stats = {
        "pelamar": db.query(Pengguna).filter_by(peran="pelamar").count(),
        "cv_dianalisis": db.query(HasilEvaluasi).count(),
        "total_perusahaan": db.query(Perusahaan).count(),
        "aktif": db.query(Perusahaan).filter_by(status_verifikasi="aktif").count(),
        "menunggu": db.query(Perusahaan).filter_by(status_verifikasi="menunggu").count(),
        "ditangguhkan": db.query(Perusahaan).filter_by(status_verifikasi="ditangguhkan").count(),
        "ditolak": db.query(Perusahaan).filter_by(status_verifikasi="ditolak").count(),
    }
    top_skills = (
        db.query(Keterampilan.nama_keterampilan, func.count(EkstraksiKeterampilan.id_hasil_ekstraksi).label("total"))
        .join(EkstraksiKeterampilan, Keterampilan.id_keterampilan == EkstraksiKeterampilan.id_keterampilan)
        .group_by(Keterampilan.nama_keterampilan)
        .order_by(func.count(EkstraksiKeterampilan.id_hasil_ekstraksi).desc())
        .limit(8)
        .all()
    )
    rubrik = db.query(VersiRubrik).filter_by(status_aktif=True).first()
    sumber_list = db.query(SumberApiLowongan).all()
    riwayat_sinkron = db.query(RiwayatSinkronisasi).order_by(RiwayatSinkronisasi.waktu_mulai.desc()).limit(5).all()
    persetujuan_count = db.query(PersetujuanData).count()
    return templates.TemplateResponse(request, "superadmin_home.html", _ctx(
        request, u, stats=stats, top_skills=top_skills, rubrik=rubrik,
        sumber_list=sumber_list, riwayat_sinkron=riwayat_sinkron, persetujuan_count=persetujuan_count
    ))


@app.post("/superadmin/sinkronisasi/{sumber_id}")
def trigger_sync(sumber_id: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    s = db.query(SumberApiLowongan).filter_by(id_sumber_api=sumber_id).first()
    if s:
        now = datetime.now(timezone.utc)
        total_jobs = db.query(Lowongan).filter_by(status_lowongan="terbuka").count()
        rec = RiwayatSinkronisasi(
            id_sumber_api=s.id_sumber_api,
            status_sinkronisasi="selesai",
            waktu_mulai=now,
            waktu_selesai=now,
            jumlah_data_diambil=total_jobs,
            jumlah_data_ditambahkan=0,
            ringkasan=f"Sinkronisasi manual oleh {u.nama_lengkap}: {total_jobs} lowongan terbuka tervalidasi.",
        )
        db.add(rec)
        db.commit()
        log_activity(db, u.id_pengguna, "SINKRONISASI_LOWONGAN", "riwayat_sinkronisasi", rec.id_riwayat_sinkronisasi, s.nama_penyedia)
    return RedirectResponse("/superadmin", status_code=303)


@app.get("/superadmin/verifikasi", response_class=HTMLResponse)
def superadmin_verify(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    waiting = db.query(Perusahaan).filter_by(status_verifikasi="menunggu").order_by(Perusahaan.nama_perusahaan).all()
    return templates.TemplateResponse(request, "superadmin_verifikasi.html", _ctx(request, u, waiting=waiting))


@app.get("/superadmin/admin", response_class=HTMLResponse)
def superadmin_admins(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    admins = db.query(Pengguna).filter_by(peran="admin").order_by(Pengguna.tanggal_daftar.desc()).all()
    return templates.TemplateResponse(request, "superadmin_admin.html", _ctx(request, u, admins=admins, error=request.query_params.get("err")))


@app.post("/superadmin/admin")
def create_admin(request: Request, nama: str = Form(...), email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    clean_email = email.strip().lower()
    if len(password) < 8 or db.query(Pengguna).filter_by(email=clean_email).first():
        return RedirectResponse("/superadmin/admin?err=Email+sudah+ada+atau+sandi+kurang+dari+8+karakter", status_code=303)
    adm = Pengguna(nama_lengkap=nama.strip(), email=clean_email, kata_sandi_hash=hash_password(password), peran="admin", status_akun="aktif")
    db.add(adm)
    db.commit()
    log_activity(db, u.id_pengguna, "TAMBAH_ADMIN", "pengguna", adm.id_pengguna, clean_email)
    return RedirectResponse("/superadmin/admin", status_code=303)


@app.post("/superadmin/user/{uid}/toggle")
def toggle_user_status(uid: str, request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    target = db.query(Pengguna).filter_by(id_pengguna=uid).first()
    if target and target.peran != "super_admin":
        target.status_akun = "nonaktif" if target.status_akun == "aktif" else "aktif"
        db.commit()
        log_activity(db, u.id_pengguna, "UBAH_STATUS_AKUN", "pengguna", uid, f"{target.email} -> {target.status_akun}")
    return RedirectResponse(request.headers.get("referer") or "/superadmin/admin", status_code=303)


@app.get("/superadmin/pelamar", response_class=HTMLResponse)
def superadmin_pelamar(request: Request, db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    pelamar_list = db.query(Pengguna).filter_by(peran="pelamar").order_by(Pengguna.tanggal_daftar.desc()).all()
    return templates.TemplateResponse(request, "superadmin_pelamar.html", _ctx(request, u, pelamar_list=pelamar_list))


@app.get("/superadmin/log", response_class=HTMLResponse)
def superadmin_log(request: Request, q: str = "", db: Session = Depends(get_db)):
    u, redir = _require_role(request, db, "super_admin")
    if redir:
        return redir
    query = db.query(LogAktivitas).order_by(LogAktivitas.waktu_aktivitas.desc())
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter((LogAktivitas.jenis_aktivitas.ilike(like)) | (LogAktivitas.keterangan.ilike(like)))
    logs = query.limit(100).all()
    return templates.TemplateResponse(request, "superadmin_log.html", _ctx(request, u, logs=logs, q=q))
