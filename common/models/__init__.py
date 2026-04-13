"""
공통 모델 패키지 초기화
모든 모델을 한 곳에서 import하여 Alembic이 인식할 수 있도록 함
"""
from common.models.project import Project, ProjectSnapshot, RepositoryType
from common.models.library import Library, ProjectLibrary, LibraryDependency
from common.models.cve import CVEEntry, CVECPEMatch, CVEAdminNote, NVDSyncHistory, CVESeverity, NVDSyncStatus
from common.models.vulnerability import (
    VulnerabilityResult, VulnerabilityLLMAdvice, VulnerabilityAdminNote,
    VulnerabilityAction, VulnerabilityStatus
)
from common.models.user import User, APIKey, AuditLog, UserRole, APIKeyType

__all__ = [
    # Project
    "Project", "ProjectSnapshot", "RepositoryType",
    # Library
    "Library", "ProjectLibrary", "LibraryDependency",
    # CVE
    "CVEEntry", "CVECPEMatch", "CVEAdminNote", "NVDSyncHistory", "CVESeverity", "NVDSyncStatus",
    # Vulnerability
    "VulnerabilityResult", "VulnerabilityLLMAdvice", "VulnerabilityAdminNote",
    "VulnerabilityAction", "VulnerabilityStatus",
    # User
    "User", "APIKey", "AuditLog", "UserRole", "APIKeyType",
]
