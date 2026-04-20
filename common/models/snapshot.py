"""프로젝트 형상 스냅샷 모델"""
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from common.database import Base, TimestampMixin


class SnapshotStatus(str, enum.Enum):
    """스냅샷 상태"""
    PENDING = "pending"
    ANALYZING = "analyzing"
    DONE = "done"
    FAILED = "failed"


class ProjectSnapshot(Base, TimestampMixin):
    """프로젝트 형상 스냅샷 (commit별)"""
    __tablename__ = "project_snapshots"
    
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    commit_hash = Column(String(40), nullable=False, comment="Git commit hash")
    commit_message = Column(String(1000), nullable=True)
    status = Column(String(20), default="pending", comment="pending/analyzing/done/failed")
    library_count = Column(Integer, default=0, comment="수집된 라이브러리 개수")
    
    # Relations
    project = relationship("Project", back_populates="snapshots")
    project_libraries = relationship("ProjectLibrary", back_populates="snapshot", cascade="all, delete-orphan")
