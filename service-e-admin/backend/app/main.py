"""
Service E Backend - 관리자 API
FastAPI 앱 진입점
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../.."))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.api.v1 import auth, projects, api_keys, vulnerabilities, cve, nvd_sync
from common.utils.logger import get_logger

logger = get_logger("vnd-admin-api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Service E Backend (vnd-admin-api) 시작 중...")
    init_db()
    # 기본 관리자 계정 생성
    from app.services.auth_service import ensure_default_admin
    ensure_default_admin()
    logger.info("Service E Backend 시작 완료")
    yield
    logger.info("Service E Backend 종료")


app = FastAPI(
    title="VND Admin API - 관리자 REST API",
    description="취약점 분석 시스템 관리자 API (프로젝트, API Key, 취약점, CVE 관리)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 라우터 등록
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(projects.router, prefix="/api/v1/projects", tags=["Projects"])
app.include_router(api_keys.router, prefix="/api/v1/api-keys", tags=["API Keys"])
app.include_router(vulnerabilities.router, prefix="/api/v1/vulnerabilities", tags=["Vulnerabilities"])
app.include_router(cve.router, prefix="/api/v1/cve", tags=["CVE Management"])
app.include_router(nvd_sync.router, prefix="/api/v1/nvd-sync", tags=["NVD Sync"])


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "vnd-admin-api"}
