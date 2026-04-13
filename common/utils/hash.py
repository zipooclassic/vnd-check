"""
해시키 생성 유틸리티
라이브러리 식별을 위한 고유 해시키 생성
"""
import hashlib


def generate_library_hash_key(name: str, version: str, ecosystem: str) -> str:
    """
    라이브러리 고유 해시키 생성 (SHA-256)
    name + version + ecosystem 조합으로 고유 식별자 생성
    """
    raw = f"{name.lower()}:{version.lower()}:{ecosystem.lower()}"
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_purl(name: str, version: str, ecosystem: str) -> str:
    """
    Package URL (PURL) 생성
    https://github.com/package-url/purl-spec
    """
    ecosystem_map = {
        "pypi": "pypi",
        "npm": "npm",
        "maven": "maven",
        "gradle": "maven",
        "go": "golang",
        "gem": "gem",
        "nuget": "nuget",
    }
    purl_type = ecosystem_map.get(ecosystem.lower(), ecosystem.lower())
    return f"pkg:{purl_type}/{name}@{version}"
