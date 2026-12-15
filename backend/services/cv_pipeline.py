import json
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from backend.config import GEMINI_MODEL, MAX_ANALYSES_PER_DAY, STORAGE_DIR
from backend.database.models import (
    DetailPreferensi,
    DetailRekomendasi,
    DokumenCV,
    EkstraksiKeterampilan,
    HasilEkstraksiCV,
    HasilEvaluasi,
    HasilPencocokan,
    KriteriaEvaluasi,
    Lowongan,
    NilaiEvaluasi,
    Pengguna,
    PersetujuanData,
    Perusahaan,
    PreferensiPelamar,
    ProsesCV,
    RiwayatPendidikanCV,
    RiwayatPengalamanCV,
    TahapProsesCV,
    VersiRubrik,
)
from backend.database.seed import get_or_create_skill
from backend.services.auth import log_activity
from backend.services.cv_files import MAX_CV_BYTES, detect_cv_kind, extract_cv_text
from backend.services.gemini_ai import AiError, analyze_cv_gemini, rank_jobs_gemini


class UserError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _exp_years(label: str) -> int:
    return {"Fresh Graduate": 0, "1-3 tahun": 1, "3-5 tahun": 3, "5+ tahun": 5}.get(label, 0)


def get_user_preferences(db: Session, user_id: str) -> dict:
    pref = db.query(PreferensiPelamar).filter_by(id_pengguna=user_id).first()
    res = {"posisi_minat": "Web Developer", "lokasi": "Jakarta", "pengalaman": "Fresh Graduate", "complete": False}
    if pref and pref.details:
        for d in pref.details:
            if d.jenis_preferensi in res:
                res[d.jenis_preferensi] = d.nilai_preferensi
        res["complete"] = True
    return res


def remaining_daily_quota(db: Session, user_id: str) -> int:
    since = _now() - timedelta(hours=24)
    used = (
        db.query(ProsesCV)
        .join(DokumenCV, ProsesCV.id_dokumen_cv == DokumenCV.id_dokumen_cv)
        .filter(DokumenCV.id_pengguna == user_id, ProsesCV.status_proses == "selesai", ProsesCV.waktu_mulai >= since)
        .count()
    )
    return max(0, MAX_ANALYSES_PER_DAY - used)


def process_cv_upload(db: Session, user: Pengguna, filename: str, raw_bytes: bytes, ip: str = "") -> str:
    if not raw_bytes:
        raise UserError("File kosong.")
    if len(raw_bytes) > MAX_CV_BYTES:
        raise UserError("Ukuran file maksimal 5 MB.")
    kind = detect_cv_kind(raw_bytes, filename)
    if not kind:
        raise UserError("Format tidak didukung. Unggah file PDF atau DOCX yang valid.")
    if remaining_daily_quota(db, user.id_pengguna) <= 0:
        raise UserError(f"Batas {MAX_ANALYSES_PER_DAY} analisis per 24 jam tercapai. Coba lagi nanti.")

    prefs = get_user_preferences(db, user.id_pengguna)
    if not prefs["complete"]:
        raise UserError("Lengkapi onboarding terlebih dahulu.")

    # Catat persetujuan pemrosesan AI ke tabel persetujuan_data
    db.add(PersetujuanData(
        id_pengguna=user.id_pengguna,
        jenis_persetujuan="pemrosesan_ai",
        versi_kebijakan="1.0",
        status_persetujuan="disetujui",
    ))

    # Ekstrak teks
    try:
        teks = extract_cv_text(raw_bytes, kind)
    except Exception:
        raise UserError("File tidak dapat dibaca. Pastikan bukan file rusak atau terkunci sandi.")
    if len(teks) < 60:
        raise UserError("Teks pada CV terlalu sedikit atau berupa gambar hasil pindai.")

    # Simpan file privat di disk lokal
    user_dir = STORAGE_DIR / user.id_pengguna
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4()}.{kind}"
    stored_path = user_dir / stored_name
    stored_path.write_bytes(raw_bytes)

    doc = DokumenCV(
        id_pengguna=user.id_pengguna,
        nama_file_asli=filename[:250],
        path_penyimpanan=str(stored_path),
        format_file=kind,
        ukuran_file_byte=len(raw_bytes),
        status_dokumen="tersimpan",
        teks_ekstrak=teks,
    )
    db.add(doc)
    db.flush()

    proses = ProsesCV(id_dokumen_cv=doc.id_dokumen_cv, status_proses="berjalan", model_ai=GEMINI_MODEL)
    db.add(proses)
    db.flush()

    def add_stage(nama: str, status: str = "selesai", err: str = None):
        now = _now()
        db.add(TahapProsesCV(id_proses_cv=proses.id_proses_cv, nama_tahap=nama, status_tahap=status, pesan_kesalahan=err, waktu_mulai=now, waktu_selesai=now))

    add_stage("Unggah & Ekstraksi Teks CV", "selesai")

    # Ambil rubrik evaluasi aktif
    rubrik = db.query(VersiRubrik).filter_by(status_aktif=True).first()
    kriteria_rows = db.query(KriteriaEvaluasi).filter_by(id_versi_rubrik=rubrik.id_versi_rubrik).all() if rubrik else []
    kriteria_names = [k.nama_kriteria for k in kriteria_rows] or [
        "Struktur & Keterbacaan (ATS)", "Relevansi Pengalaman", "Dampak & Pencapaian Terukur", "Kelengkapan Keterampilan"
    ]
    kriteria_map = {k.nama_kriteria.lower(): k for k in kriteria_rows}

    # Panggil Gemini API untuk analisis & ekstraksi terstruktur
    try:
        ai_res = analyze_cv_gemini(teks, prefs["posisi_minat"], prefs["lokasi"], prefs["pengalaman"], kriteria_names)
        add_stage("Analisis & Ekstraksi Gemini AI", "selesai")
    except AiError as e:
        add_stage("Analisis & Ekstraksi Gemini AI", "gagal", e.message)
        proses.status_proses = "gagal"
        proses.pesan_error = e.message
        proses.waktu_selesai = _now()
        db.commit()
        raise

    # Simpan hasil_evaluasi & nilai_evaluasi
    evaluasi = HasilEvaluasi(
        id_proses_cv=proses.id_proses_cv,
        id_versi_rubrik=rubrik.id_versi_rubrik if rubrik else None,
        skor_total=int(round(ai_res.skor)),
        ringkasan_hasil=ai_res.ringkasan,
        kelebihan_json=json.dumps(ai_res.kelebihan, ensure_ascii=False),
        kekurangan_json=json.dumps(ai_res.kekurangan, ensure_ascii=False),
        keterampilan_kurang_json=json.dumps(ai_res.keterampilan_perlu_ditambah, ensure_ascii=False),
        saran_perbaikan_json=json.dumps([s.model_dump() for s in ai_res.saran_per_bagian], ensure_ascii=False),
    )
    db.add(evaluasi)
    db.flush()

    for asp in ai_res.rincian_aspek:
        kr = kriteria_map.get(asp.aspek.lower())
        db.add(NilaiEvaluasi(
            id_hasil_evaluasi=evaluasi.id_hasil_evaluasi,
            id_kriteria_evaluasi=kr.id_kriteria_evaluasi if kr else None,
            nama_aspek=asp.aspek,
            nilai=int(round(asp.skor)),
            bobot_kriteria=kr.bobot if kr else 25.0,
            catatan_perbaikan=asp.catatan,
        ))

    # Simpan hasil_ekstraksi_cv + pendidikan + pengalaman + keterampilan
    ekstraksi = HasilEkstraksiCV(id_proses_cv=proses.id_proses_cv, teks_ringkasan=ai_res.ringkasan)
    db.add(ekstraksi)
    db.flush()

    for pd in ai_res.riwayat_pendidikan[:10]:
        if pd.nama_institusi.strip():
            db.add(RiwayatPendidikanCV(
                id_hasil_ekstraksi=ekstraksi.id_hasil_ekstraksi,
                nama_institusi=pd.nama_institusi[:180],
                jenjang_pendidikan=pd.jenjang_pendidikan[:60],
                program_studi=pd.program_studi[:120],
                tahun_mulai=pd.tahun_mulai[:20],
                tahun_selesai=pd.tahun_selesai[:20],
                ipk_nilai=pd.ipk_nilai[:20],
            ))
    for pg in ai_res.riwayat_pengalaman[:15]:
        if pg.nama_perusahaan.strip() or pg.posisi_jabatan.strip():
            db.add(RiwayatPengalamanCV(
                id_hasil_ekstraksi=ekstraksi.id_hasil_ekstraksi,
                nama_perusahaan=(pg.nama_perusahaan or "-")[:180],
                posisi_jabatan=(pg.posisi_jabatan or "-")[:140],
                deskripsi_pekerjaan=pg.deskripsi_pekerjaan,
                tahun_mulai=pg.tahun_mulai[:20],
                tahun_selesai=pg.tahun_selesai[:20],
            ))

    seen_sk = set()
    for sk_name in ai_res.keterampilan_terdeteksi:
        low = sk_name.strip().lower()
        if not low or low in seen_sk:
            continue
        seen_sk.add(low)
        sk = get_or_create_skill(db, sk_name)
        db.add(EkstraksiKeterampilan(id_hasil_ekstraksi=ekstraksi.id_hasil_ekstraksi, id_keterampilan=sk.id_keterampilan))

    # Pencocokan lowongan aktif dari perusahaan berstatus 'aktif'
    pencocokan = HasilPencocokan(id_proses_cv=proses.id_proses_cv, status_pencocokan="selesai")
    db.add(pencocokan)
    db.flush()

    active_jobs = (
        db.query(Lowongan)
        .join(Perusahaan, Lowongan.id_perusahaan == Perusahaan.id_perusahaan)
        .filter(Perusahaan.status_verifikasi == "aktif", Lowongan.status_lowongan == "terbuka")
        .all()
    )

    have_skills = {s.strip().lower() for s in ai_res.keterampilan_terdeteksi}
    user_years = _exp_years(prefs["pengalaman"])
    user_loc = prefs["lokasi"].lower()
    pos_words = [w for w in prefs["posisi_minat"].lower().split() if len(w) > 2]

    scored = []
    for j in active_jobs:
        j_skills = [rel.keterampilan.nama_keterampilan for rel in j.keterampilan_rel]
        overlap = sum(1 for s in j_skills if s.lower() in have_skills)
        loc_ok = user_loc in j.lokasi.lower() or "remote" in j.lokasi.lower() or "hybrid" in j.lokasi.lower()
        exp_ok = j.pengalaman_minimal <= user_years + 1
        title_hit = any(w in j.judul_posisi.lower() for w in pos_words)
        if (overlap > 0 or title_hit) and exp_ok:
            score = overlap * 3 + (2 if loc_ok else 0) + (3 if title_hit else 0)
            scored.append((score, j, j_skills))

    scored.sort(key=lambda x: x[0], reverse=True)
    candidates = [
        {
            "id_lowongan": j.id_lowongan,
            "judul_posisi": j.judul_posisi,
            "perusahaan": j.perusahaan.nama_perusahaan,
            "lokasi": j.lokasi,
            "pengalaman_minimal": j.pengalaman_minimal,
            "keterampilan": sk,
            "deskripsi": j.deskripsi_pekerjaan[:500],
        }
        for _, j, sk in scored[:15]
    ]

    if candidates:
        try:
            ranked = rank_jobs_gemini(
                {
                    "ringkasan": ai_res.ringkasan,
                    "keterampilan": ai_res.keterampilan_terdeteksi,
                    "posisi_minat": prefs["posisi_minat"],
                    "lokasi": prefs["lokasi"],
                    "pengalaman": prefs["pengalaman"],
                },
                candidates,
            )
            valid_ids = {c["id_lowongan"] for c in candidates}
            used_ids = set()
            rank_num = 1
            for rec in ranked.rekomendasi:
                if rec.id_lowongan in valid_ids and rec.id_lowongan not in used_ids:
                    used_ids.add(rec.id_lowongan)
                    db.add(DetailRekomendasi(
                        id_hasil_pencocokan=pencocokan.id_hasil_pencocokan,
                        id_lowongan=rec.id_lowongan,
                        skor_kesesuaian_skill=int(round(rec.skor_kesesuaian_skill)),
                        skor_kesesuaian_pengalaman=int(round(rec.skor_kesesuaian_pengalaman)),
                        skor_kesesuaian_pendidikan=int(round(rec.skor_kesesuaian_pendidikan)),
                        skor_preferensi_kerja=int(round(rec.skor_preferensi_kerja)),
                        skor_kecocokan=int(round(rec.skor_kecocokan)),
                        peringkat=rank_num,
                        alasan_kecocokan=rec.alasan_kecocokan,
                        keterampilan_kurang_json=json.dumps(rec.keterampilan_kurang, ensure_ascii=False),
                    ))
                    rank_num += 1
            add_stage("Pencocokan & Peringkat Lowongan", "selesai")
        except AiError as e:
            add_stage("Pencocokan & Peringkat Lowongan", "gagal", e.message)
    else:
        add_stage("Pencocokan & Peringkat Lowongan", "selesai")

    proses.status_proses = "selesai"
    proses.waktu_selesai = _now()
    db.commit()

    log_activity(db, user.id_pengguna, "ANALISIS_CV", "proses_cv", proses.id_proses_cv, f"{doc.nama_file_asli} (skor {evaluasi.skor_total})", alamat_ip=ip)
    return proses.id_proses_cv
