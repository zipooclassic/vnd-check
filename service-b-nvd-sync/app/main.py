"""
Service B - NVD 취약점 수집 서비스
FastAPI 앱 진입점
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.api.v1 import nvd, cve
from common.utils.logger import get_logger

logger = get_logger("vnd-nvd-sync")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Service B (vnd-nvd-sync) 시작 중...")
    init_db()
    from app.services.scheduler_service import start_scheduler
    start_scheduler()
    logger.info("Service B 시작 완료")
    yield
    logger.info("Service B 종료 중...")
    from app.services.scheduler_service import stop_scheduler
    stop_scheduler()


app = FastAPI(
    title="VND NVD Sync - NVD 취약점 수집 서비스",
    description="NVD REST API v2.0을 통해 CVE 데이터를 수집하고 DB에 저장합니다.",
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

app.include_router(nvd.router, prefix="/api/v1/nvd", tags=["NVD Sync"])
app.include_router(cve.router, prefix="/api/v1/cve", tags=["CVE"])


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "vnd-nvd-sync"}
