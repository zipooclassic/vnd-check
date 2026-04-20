"""해시 유틸리티"""
import hashlib


def calculate_hash(content: str) -> str:
    """SHA256 해시 계산"""
    return hashlib.sha256(content.encode()).hexdigest()
