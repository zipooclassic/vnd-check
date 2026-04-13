"""
공통 SQLAlchemy Base 모델 및 DB 연결 설정
모든 서비스에서 공유하는 DB 모델 기반 클래스
"""
from datetime import datetime
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from sqlalchemy import Column, Integer, DateTime, String
import os


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///d:/develop/workspace/devspace/vnd-chechk/data/vnd.db")

# SQLite 전용: WAL 모드 및 외래키 활성화
def _set_sqlite_pragma(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str = DATABASE_URL):
    """DB 엔진 생성 (SQLite/PostgreSQL 자동 감지)"""
    if database_url.startswith("sqlite"):
        # SQLite: 데이터 디렉토리 생성
        db_path = database_url.replace("sqlite:///", "")
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            echo=os.getenv("LOG_LEVEL", "INFO") == "DEBUG",
        )
        event.listen(engine, "connect", _set_sqlite_pragma)
    else:
        # PostgreSQL
        engine = create_engine(
            database_url,
            pool_size=10,
            max_overflow=20,
            echo=os.getenv("LOG_LEVEL", "INFO") == "DEBUG",
        )
    return engine


class Base(DeclarativeBase):
    """모든 모델의 기반 클래스"""
    __allow_unmapped__ = True  # SQLAlchemy 2.0: 레거시 Column() 스타일 어노테이션 허용


class TimestampMixin:
    """생성/수정 시간 자동 관리 Mixin"""
    # 타입 어노테이션 없이 Column만 정의 (SQLAlchemy 2.0 호환)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
