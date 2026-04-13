"""
Service E Backend DB 연결 설정
"""
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator
from app.config import settings
from common.database import create_db_engine, Base
from common.models import *

engine = create_db_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
