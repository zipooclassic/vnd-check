"""
Service A - 형상관리 라이브러리 수집 서비스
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
from app.api.v1 import projects, repositories, webhooks
from common.utils.logger import get_logger

logger = get_logger("vnd-collector")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 시작/종료 시 실행"""
    logger.info("Service A (vnd-collector) 시작 중...")
    init_db()
    # 스케줄러 시작
    from app.services.scheduler_service import start_scheduler
    start_scheduler()
    logger.info("Service A 시작 완료")
    yield
    logger.info("Service A 종료 중...")
    from app.services.scheduler_service import stop_scheduler
    stop_scheduler()


app = FastAPI(
    title="VND Collector - 형상관리 라이브러리 수집 서비스",
    description="GitHub/GitLab 저장소에서 의존성 라이브러리를 수집하여 DB에 저장합니다.",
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
app.include_router(projects.router, prefix="/api/v1/projects", tags=["Projects"])
app.include_router(repositories.router, prefix="/api/v1/repositories", tags=["Repositories"])
app.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "vnd-collector"}
