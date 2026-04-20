"""프로젝트 설정 관리"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """전역 설정"""

    # 앱
    app_name: str = "VND-Check"
    app_version: str = "4.0.0"
    debug: bool = False

    # 데이터베이스
    database_url: str = "sqlite:///./vnd.db"
    database_pool_size: int = 5
    database_max_overflow: int = 10

    # 보안
    secret_key: str = "your-secret-key-change-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # 서비스 URL
    service_a_url: str = "http://localhost:8001"
    service_b_url: str = "http://localhost:8002"
    service_c_url: str = "http://localhost:8003"
    service_d_url: str = "http://localhost:8004"

    # 외부 API
    osv_dev_api_url: str = "https://api.osv.dev/v1"
    deps_dev_api_url: str = "https://api.deps.dev/v3"
    github_api_url: str = "https://api.github.com"
    gitlab_api_url: str = "https://gitlab.com/api/v4"

    # LLM
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-opus-4-6"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


settings = Settings()
