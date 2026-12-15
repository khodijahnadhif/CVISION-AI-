import bcrypt
from typing import Optional
from fastapi import Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session
from backend.config import SECRET_KEY
from backend.database.models import LogAktivitas, Pengguna

COOKIE_NAME = "cvision_session"
MAX_AGE = 60 * 60 * 8  # 8 jam
_signer = URLSafeTimedSerializer(SECRET_KEY, salt="cvision-auth")


def hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_session_token(user_id: str, role: str) -> str:
    return _signer.dumps({"uid": user_id, "role": role})


def read_session_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    try:
        return _signer.loads(token, max_age=MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(request: Request, db: Session) -> Optional[Pengguna]:
    data = read_session_token(request.cookies.get(COOKIE_NAME))
    if not data:
        return None
    user = db.query(Pengguna).filter_by(id_pengguna=data.get("uid")).first()
    if not user or user.status_akun != "aktif":
        return None
    return user


def home_for_role(role: str) -> str:
    if role == "super_admin":
        return "/superadmin"
    if role == "admin":
        return "/admin"
    return "/dashboard"


def log_activity(
    db: Session,
    user_id: str,
    jenis_aktivitas: str,
    jenis_entitas: str = "sistem",
    id_entitas: Optional[str] = None,
    keterangan: Optional[str] = None,
    nilai_sebelum: Optional[str] = None,
    nilai_sesudah: Optional[str] = None,
    alamat_ip: Optional[str] = None,
):
    db.add(LogAktivitas(
        id_pengguna=user_id,
        jenis_aktivitas=jenis_aktivitas,
        jenis_entitas=jenis_entitas,
        id_entitas=id_entitas,
        keterangan=keterangan,
        nilai_sebelum=nilai_sebelum,
        nilai_sesudah=nilai_sesudah,
        alamat_ip=alamat_ip,
    ))
    db.commit()
