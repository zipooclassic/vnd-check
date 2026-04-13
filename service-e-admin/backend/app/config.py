"""
Service E Backend 설정 관리
"""
import os
from pydantic_settings import BaseSettings
from typing import List

# 루트 .env 파일 경로 (app/ → backend/ → service-e-admin/ → vnd-chechk/)
_ROOT_ENV = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env")
_ROOT_ENV = os.path.normpath(_ROOT_ENV)


class Settings(BaseSettings):
    database_url: str = "sqlite:///d:/develop/workspace/devspace/vnd-chechk/data/vnd.db"
    service_a_url: str = "http://localhost:8001"
    service_b_url: str = "http://localhost:8002"
    service_c_url: str = "http://localhost:8003"
    service_d_url: str = "http://localhost:8004"
    secret_key: str = "change-this-secret"
    encryption_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    admin_password: str = "admin1234!"
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000"]

    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # 루트 .env의 다른 서비스 변수 무시


settings = Settings()
