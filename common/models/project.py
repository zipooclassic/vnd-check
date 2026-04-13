"""
공통 DB 모델 - 프로젝트 및 형상관리 관련 테이블
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum

from common.database import Base, TimestampMixin


class RepositoryType(str, enum.Enum):
    GITHUB = "github"
    GITLAB = "gitlab"


class Project(Base, TimestampMixin):
    """등록된 형상관리 프로젝트"""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, comment="프로젝트명")
    description = Column(Text, nullable=True, comment="프로젝트 설명")
    repo_type = Column(Enum(RepositoryType), nullable=False, comment="저장소 유형")
    repo_url = Column(String(500), nullable=False, comment="저장소 URL")
    repo_owner = Column(String(200), nullable=False, comment="저장소 소유자/조직")
    repo_name = Column(String(200), nullable=False, comment="저장소 이름")
    branch = Column(String(200), nullable=False, default="main", comment="대상 브랜치")
    is_active = Column(Boolean, default=True, nullable=False, comment="활성 여부")
    webhook_secret = Column(String(200), nullable=True, comment="Webhook 서명 시크릿")
    last_analyzed_at = Column(DateTime, nullable=True, comment="마지막 분석 시간")
    auto_analyze = Column(Boolean, default=True, nullable=False, comment="변경 시 자동 분석 여부")
    api_key_id = Column(Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True, comment="인증에 사용할 API Key ID")

    # Relations
    snapshots = relationship("ProjectSnapshot", back_populates="project", cascade="all, delete-orphan")
    project_libraries = relationship("ProjectLibrary", back_populates="project", cascade="all, delete-orphan")


class ProjectSnapshot(Base, TimestampMixin):
    """형상 변경 시점별 스냅샷 이력"""
    __tablename__ = "project_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    commit_hash = Column(String(64), nullable=False, comment="커밋 해시")
    commit_message = Column(Text, nullable=True, comment="커밋 메시지")
    commit_author = Column(String(200), nullable=True, comment="커밋 작성자")
    committed_at = Column(DateTime, nullable=True, comment="커밋 시간")
    library_count = Column(Integer, default=0, comment="수집된 라이브러리 수")
    status = Column(String(50), default="pending", comment="분석 상태: pending/processing/done/failed")
    error_message = Column(Text, nullable=True, comment="오류 메시지")

    # Relations
    project = relationship("Project", back_populates="snapshots")
    project_libraries = relationship("ProjectLibrary", back_populates="snapshot")
