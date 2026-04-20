"""
Service A DB 연결 설정
"""
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from common.database import async_engine, Base
from common.models import *  # 모든 모델 import (Alembic 인식용)


AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def init_db():
    """DB 테이블 생성 (개발용, 운영은 Alembic 마이그레이션 사용)"""
    # 비동기 엔진의 동기 초기화
    import asyncio

    async def async_init():
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(async_init())


async def get_db() -> AsyncSession:
    """FastAPI 의존성 주입용 DB 세션"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
