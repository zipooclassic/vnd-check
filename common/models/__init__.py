"""ORM 모델 - 모든 테이블 임포트 (Alembic autogenerate 인식용)"""
from .project import Project
from .snapshot import ProjectSnapshot, SnapshotStatus
from .repository import RepositoryType
from .library import Library, ProjectLibrary, LibraryDependency
from .cve import CVEEntry, CVECPEMatch, CVEAdminNote, NVDSyncHistory, CVESeverity, NVDSyncStatus
from .vulnerability import (
    VulnerabilityResult,
    VulnerabilityLLMAdvice,
    VulnerabilityAdminNote,
    VulnerabilityAction,
    VulnerabilityStatus,
)
from .user import User, APIKey, AuditLog, UserRole, APIKeyType

__all__ = [
    "Project",
    "ProjectSnapshot",
    "SnapshotStatus",
    "RepositoryType",
    "Library",
    "ProjectLibrary",
    "LibraryDependency",
    "CVEEntry",
    "CVECPEMatch",
    "CVEAdminNote",
    "NVDSyncHistory",
    "CVESeverity",
    "NVDSyncStatus",
    "VulnerabilityResult",
    "VulnerabilityLLMAdvice",
    "VulnerabilityAdminNote",
    "VulnerabilityAction",
    "VulnerabilityStatus",
    "User",
    "APIKey",
    "AuditLog",
    "UserRole",
    "APIKeyType",
]
