"""
공통 DB 모델 - NVD CVE 취약점 관련 테이블
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, JSON, Enum
from sqlalchemy.orm import relationship
import enum

from common.database import Base, TimestampMixin


class CVESeverity(str, enum.Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"


class NVDSyncStatus(str, enum.Enum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PARTIAL = "partial"


class CVEEntry(Base, TimestampMixin):
    """NVD에서 수집한 CVE 기본 정보"""
    __tablename__ = "cve_entries"

    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(30), nullable=False, unique=True, index=True, comment="CVE ID (CVE-2024-XXXXX)")
    description = Column(Text, nullable=True, comment="취약점 설명 (영문)")
    cvss_v3_score = Column(Float, nullable=True, comment="CVSS v3 Score (0.0~10.0)")
    cvss_v3_vector = Column(String(200), nullable=True, comment="CVSS v3 Vector String")
    cvss_v4_score = Column(Float, nullable=True, comment="CVSS v4 Score")
    cvss_v4_vector = Column(String(200), nullable=True, comment="CVSS v4 Vector String")
    severity = Column(Enum(CVESeverity), nullable=True, index=True, comment="심각도")
    cwe_ids = Column(JSON, nullable=True, comment="CWE ID 목록 ['CWE-79', ...]")
    reference_urls = Column(JSON, nullable=True, comment="참조 URL 목록")
    published_date = Column(DateTime, nullable=True, index=True, comment="NVD 공개일")
    last_modified_date = Column(DateTime, nullable=True, index=True, comment="마지막 수정일")
    nvd_status = Column(String(50), nullable=True, comment="NVD 상태 (Analyzed, Modified 등)")

    # Relations
    cpe_matches = relationship("CVECPEMatch", back_populates="cve", cascade="all, delete-orphan")
    admin_notes = relationship("CVEAdminNote", back_populates="cve", cascade="all, delete-orphan")
    vulnerability_results = relationship("VulnerabilityResult", back_populates="cve")


class CVECPEMatch(Base):
    """CVE-CPE 매핑 (영향 받는 제품 및 버전 범위)"""
    __tablename__ = "cve_cpe_matches"

    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(30), ForeignKey("cve_entries.cve_id", ondelete="CASCADE"), nullable=False, index=True)
    cpe_uri = Column(String(500), nullable=False, comment="CPE URI")
    version_start_including = Column(String(100), nullable=True, comment="영향 버전 시작 (포함)")
    version_start_excluding = Column(String(100), nullable=True, comment="영향 버전 시작 (미포함)")
    version_end_including = Column(String(100), nullable=True, comment="영향 버전 끝 (포함)")
    version_end_excluding = Column(String(100), nullable=True, comment="영향 버전 끝 (미포함)")
    vulnerable = Column(Integer, default=1, comment="취약 여부 (1=취약)")

    # Relations
    cve = relationship("CVEEntry", back_populates="cpe_matches")


class CVEAdminNote(Base, TimestampMixin):
    """CVE 단위 관리자 조치법 (프로젝트 무관 독립 관리) - REQ-E-004"""
    __tablename__ = "cve_admin_notes"

    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(30), ForeignKey("cve_entries.cve_id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(300), nullable=False, comment="조치법 제목")
    content = Column(Text, nullable=False, comment="조치법 내용 (마크다운)")
    author_id = Column(Integer, ForeignKey("users.id"), nullable=True, comment="등록 관리자 ID")

    # Relations
    cve = relationship("CVEEntry", back_populates="admin_notes")
    author = relationship("User", foreign_keys=[author_id])


class NVDSyncHistory(Base):
    """NVD 동기화 이력"""
    __tablename__ = "nvd_sync_history"

    id = Column(Integer, primary_key=True, index=True)
    sync_type = Column(String(20), nullable=False, comment="동기화 유형: full/incremental")
    status = Column(Enum(NVDSyncStatus), nullable=False, default=NVDSyncStatus.RUNNING)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    total_fetched = Column(Integer, default=0, comment="수집된 CVE 수")
    total_inserted = Column(Integer, default=0, comment="신규 저장 수")
    total_updated = Column(Integer, default=0, comment="업데이트 수")
    error_message = Column(Text, nullable=True, comment="오류 메시지")
    sync_from_date = Column(DateTime, nullable=True, comment="증분 수집 시작 날짜")
    sync_to_date = Column(DateTime, nullable=True, comment="증분 수집 종료 날짜")
    # 전체 동기화 재개용: 마지막으로 완료된 연도 (연도별 배치 페이징)
    last_sync_year = Column(Integer, nullable=True, comment="전체 동기화 마지막 처리 연도 (재개 지점)")

