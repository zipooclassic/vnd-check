"""프로젝트 모델"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Index
from common.database import Base


class Project(Base):
    """프로젝트 정보"""
    __tablename__ = "projects"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, unique=True)
    description = Column(String(1000), nullable=True)
    repo_url = Column(String(255), nullable=False)
    repo_type = Column(String(20), default="github")  # github, gitlab
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        Index("idx_project_name", "name"),
        Index("idx_project_created", "created_at"),
    )
