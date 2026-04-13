"""
Service A 설정 관리
"""
import os
from pydantic_settings import BaseSettings
from typing import List

# 루트 .env 파일 경로 (app/ → service-a-collector/ → vnd-chechk/)
_ROOT_ENV = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))


class Settings(BaseSettings):
    # DB
    database_url: str = "sqlite:///d:/develop/workspace/devspace/vnd-chechk/data/vnd.db"

    # 서비스 URL
    service_c_url: str = "http://localhost:8003"

    # GitHub/GitLab
    github_token: str = ""
    gitlab_token: str = ""
    gitlab_url: str = "https://gitlab.com"

    # 보안
    encryption_key: str = ""
    secret_key: str = ""

    # 스케줄러
    collector_poll_interval_minutes: int = 60

    # 로그
    log_level: str = "INFO"

    # CORS
    cors_origins: List[str] = ["http://localhost:3000"]

    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


settings = Settings()
