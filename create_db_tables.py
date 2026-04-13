"""library_dependencies 테이블 직접 생성"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

# DB URL 직접 지정
SQLITE_URL = "sqlite:///data/vnd.db"

from sqlalchemy import create_engine
from common.database import Base
from common.models import *  # 모든 모델 로드

print("인식된 테이블 목록:")
for t in Base.metadata.sorted_tables:
    print(f"  - {t.name}")

engine = create_engine(SQLITE_URL, connect_args={"check_same_thread": False})
print("\nDB 테이블 생성 중...")
Base.metadata.create_all(bind=engine)
print("완료!")
