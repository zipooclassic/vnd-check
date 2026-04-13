"""
암호화/복호화 유틸리티
API Key 등 민감 정보를 Fernet 대칭키 암호화로 저장
"""
import os
import base64
from pathlib import Path
from cryptography.fernet import Fernet


def _load_encryption_key() -> str:
    """ENCRYPTION_KEY를 환경변수 → 루트 .env 순서로 탐색"""
    # 1. OS 환경변수에 있으면 우선 사용
    key = os.getenv("ENCRYPTION_KEY", "")
    if key:
        return key

    # 2. 루트 .env 파일에서 직접 읽기 (python-dotenv 없이 파싱)
    # common/utils/crypto.py 기준으로 루트를 탐색
    current = Path(__file__).resolve()
    for parent in current.parents:
        env_file = parent / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("ENCRYPTION_KEY=") and not line.startswith("#"):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
            break  # .env 파일을 찾았지만 키가 없는 경우

    return ""


def _get_fernet() -> Fernet:
    """암호화 키를 로드하여 Fernet 인스턴스 반환"""
    raw_key = _load_encryption_key()
    if not raw_key:
        raise ValueError("ENCRYPTION_KEY 환경변수가 설정되지 않았습니다. .env 파일을 확인하세요.")
    # 32바이트로 맞추고 base64 URL-safe 인코딩
    key_bytes = raw_key.encode()[:32].ljust(32, b"0")
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    return Fernet(fernet_key)


def encrypt_value(plain_text: str) -> str:
    """평문 문자열을 암호화하여 반환"""
    f = _get_fernet()
    return f.encrypt(plain_text.encode()).decode()


def decrypt_value(encrypted_text: str) -> str:
    """암호화된 문자열을 복호화하여 반환"""
    f = _get_fernet()
    return f.decrypt(encrypted_text.encode()).decode()


def mask_key(value: str, visible_chars: int = 4) -> str:
    """API Key를 마스킹하여 반환 (앞 N자리만 표시)"""
    if len(value) <= visible_chars:
        return "*" * len(value)
    return value[:visible_chars] + "*" * (len(value) - visible_chars)
