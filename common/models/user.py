"""
공통 DB 모델 - 사용자, 권한, API Key, 감사 로그 테이블
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum

from common.database import Base, TimestampMixin


class UserRole(str, enum.Enum):
    ADMIN = "admin"         # 전체 관리자
    SECURITY = "security"   # 보안 담당자
    DEVELOPER = "developer" # 개발자 (읽기 전용)


class User(Base, TimestampMixin):
    """관리자 사용자"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), nullable=False, unique=True, index=True)
    email = Column(String(200), nullable=True, unique=True, index=True)
    hashed_password = Column(String(200), nullable=False)
    full_name = Column(String(200), nullable=True)
    role = Column(Enum(UserRole), default=UserRole.DEVELOPER, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_login_at = Column(DateTime, nullable=True)


class APIKeyType(str, enum.Enum):
    NVD = "nvd"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GITHUB = "github"
    GITLAB = "gitlab"
    OTHER = "other"


class APIKey(Base, TimestampMixin):
    """API Key 통합 관리 (암호화 저장)"""
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, comment="Key 이름/설명")
    key_type = Column(Enum(APIKeyType), nullable=False, index=True, comment="Key 유형")
    encrypted_value = Column(Text, nullable=False, comment="암호화된 Key 값")
    extra_config = Column(Text, nullable=True, comment="추가 설정 (JSON: model, url 등)")
    is_active = Column(Boolean, default=True, nullable=False, comment="활성 여부")
    last_used_at = Column(DateTime, nullable=True, comment="마지막 사용 시간")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Relations
    creator = relationship("User", foreign_keys=[created_by])


class AuditLog(Base):
    """시스템 감사 로그"""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String(100), nullable=False, comment="수행 액션 (create/update/delete/analyze/sync)")
    resource_type = Column(String(100), nullable=False, comment="대상 리소스 유형 (project/cve/vulnerability/api_key)")
    resource_id = Column(String(100), nullable=True, comment="대상 리소스 ID")
    detail = Column(Text, nullable=True, comment="상세 내용 (JSON)")
    ip_address = Column(String(50), nullable=True, comment="요청 IP")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relations
    user = relationship("User", foreign_keys=[user_id])
