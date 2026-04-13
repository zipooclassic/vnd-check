"""
Service E Backend - JWT 인증 서비스
"""
from datetime import datetime, timedelta
from typing import Optional
import hashlib
import hmac
import os
import base64
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from common.models import User, UserRole
from common.utils.logger import get_logger

logger = get_logger("vnd-admin-api.auth")

# PBKDF2-HMAC-SHA256 기반 비밀번호 해싱 (표준 라이브러리, Python 3.x 완전 호환)
_ITERATIONS = 260000
_HASH_NAME = "sha256"
_SALT_BYTES = 16


def hash_password(password: str) -> str:
    """비밀번호를 PBKDF2-HMAC-SHA256으로 해싱"""
    salt = os.urandom(_SALT_BYTES)
    dk = hashlib.pbkdf2_hmac(_HASH_NAME, password.encode("utf-8"), salt, _ITERATIONS)
    # 형식: pbkdf2:sha256:iterations$salt_b64$hash_b64
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(dk).decode("ascii")
    return f"pbkdf2:{_HASH_NAME}:{_ITERATIONS}${salt_b64}${hash_b64}"


def verify_password(plain: str, hashed: str) -> bool:
    """비밀번호 검증"""
    try:
        parts = hashed.split("$")
        if len(parts) != 3:
            return False
        header, salt_b64, hash_b64 = parts
        _, hash_name, iterations_str = header.split(":")
        iterations = int(iterations_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        dk = hashlib.pbkdf2_hmac(hash_name, plain.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    user = db.query(User).filter(User.username == username, User.is_active == True).first()
    if not user or not verify_password(password, user.hashed_password):
        return None
    user.last_login_at = datetime.utcnow()
    db.commit()
    return user


def ensure_default_admin():
    """기본 관리자 계정 생성 (최초 실행 시)"""
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == "admin").first()
        if not existing:
            admin = User(
                username="admin",
                email="admin@vnd-check.local",
                hashed_password=hash_password(settings.admin_password),
                full_name="시스템 관리자",
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            logger.info("기본 관리자 계정 생성 완료 (username: admin)")
    finally:
        db.close()
