"""
Service C - 취약점 도출 서비스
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
from app.api.v1 import analyze, vulnerabilities
from common.utils.logger import get_logger

logger = get_logger("vnd-analyzer")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Service C (vnd-analyzer) 시작 중...")
    init_db()
    logger.info("Service C 시작 완료")
    yield
    logger.info("Service C 종료")


app = FastAPI(
    title="VND Analyzer - 취약점 도출 서비스",
    description="라이브러리-CVE 매핑을 통해 취약점을 도출하고 LLM 조치법을 저장합니다.",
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

app.include_router(analyze.router, prefix="/api/v1/analyze", tags=["Analyze"])
app.include_router(vulnerabilities.router, prefix="/api/v1/vulnerabilities", tags=["Vulnerabilities"])


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "vnd-analyzer"}
