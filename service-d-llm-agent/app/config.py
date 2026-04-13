"""
Service D 설정 관리
"""
import os
from pydantic_settings import BaseSettings
from typing import List

# 루트 .env 파일 경로
_ROOT_ENV = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))


class Settings(BaseSettings):
    database_url: str = "sqlite:///d:/develop/workspace/devspace/vnd-chechk/data/vnd.db"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-20241022"
    default_llm_provider: str = "openai"
    llm_cache_ttl_seconds: int = 604800
    encryption_key: str = ""
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000"]

    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
