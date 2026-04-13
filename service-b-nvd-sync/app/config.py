"""
Service B 설정 관리
"""
import os
from pydantic_settings import BaseSettings
from typing import List

# 루트 .env 파일 경로
_ROOT_ENV = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))


class Settings(BaseSettings):
    database_url: str = "sqlite:///d:/develop/workspace/devspace/vnd-chechk/data/vnd.db"
    service_c_url: str = "http://localhost:8003"
    nvd_api_key: str = ""
    nvd_sync_hour: int = 2
    nvd_sync_minute: int = 0
    encryption_key: str = ""
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000"]

    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
