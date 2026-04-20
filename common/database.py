"""데이터베이스 연결 및 세션 관리"""
from datetime import datetime
from sqlalchemy import Column, DateTime, create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from common.config import settings

# Base 모델 (모든 ORM 모델이 상속)
Base = declarative_base()


class TimestampMixin:
    """타임스탐프 자동 추가 믹스인"""
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


def get_database_url() -> str:
    """데이터베이스 URL 반환"""
    if "sqlite" in settings.database_url:
        # SQLite는 aiosqlite 드라이버 사용 (비동기 지원)
        return settings.database_url.replace("sqlite:///", "sqlite+aiosqlite:///")
    else:
        # PostgreSQL 등은 asyncpg 비동기 드라이버 사용
        return settings.database_url.replace("postgresql://", "postgresql+asyncpg://")


# 비동기 엔진 (프로덕션 권장)
async_engine = create_async_engine(
    get_database_url(),
    echo=settings.debug,
    future=True,
)

# 비동기 세션 팩토리
AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db_session() -> AsyncSession:
    """의존성 주입용 DB 세션"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    """데이터베이스 테이블 생성"""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
