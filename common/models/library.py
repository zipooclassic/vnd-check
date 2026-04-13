"""
LibraryDependency 모델 - Adjacency List 방식 계층 구조 저장
부모→자식 관계로 전이 의존성 계층 저장
"""
from sqlalchemy import Column, Integer, String, Boolean, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from common.database import Base, TimestampMixin


class Library(Base, TimestampMixin):
    """수집된 라이브러리 마스터 정보"""
    __tablename__ = "libraries"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(300), nullable=False, comment="라이브러리명")
    version = Column(String(100), nullable=False, comment="버전")
    ecosystem = Column(String(50), nullable=False, comment="패키지 생태계: pypi/npm/maven/gradle/go/gem/nuget")
    hash_key = Column(String(64), nullable=False, unique=True, index=True, comment="SHA-256 해시키 (name+version+ecosystem)")
    cpe_uri = Column(String(500), nullable=True, comment="CPE URI (cpe:2.3:a:...)")
    purl = Column(String(500), nullable=True, comment="Package URL (pkg:pypi/requests@2.31.0)")
    homepage_url = Column(String(500), nullable=True, comment="라이브러리 홈페이지")

    __table_args__ = (
        UniqueConstraint("name", "version", "ecosystem", name="uq_library_nvec"),
    )

    # Relations
    project_libraries = relationship("ProjectLibrary", back_populates="library")
    dep_as_parent = relationship(
        "LibraryDependency",
        foreign_keys="LibraryDependency.parent_lib_id",
        back_populates="parent_lib",
    )
    dep_as_child = relationship(
        "LibraryDependency",
        foreign_keys="LibraryDependency.child_lib_id",
        back_populates="child_lib",
    )


class ProjectLibrary(Base, TimestampMixin):
    """프로젝트-라이브러리 매핑 (스냅샷별, 직접 의존성)"""
    __tablename__ = "project_libraries"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_id = Column(Integer, ForeignKey("project_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    library_id = Column(Integer, ForeignKey("libraries.id"), nullable=False, index=True)
    is_direct = Column(Boolean, default=True, nullable=False, comment="직접 의존성 여부")
    dependency_path = Column(Text, nullable=True, comment="의존성 경로 (A -> B -> C)")
    source_file = Column(String(500), nullable=True, comment="의존성 파일 경로")

    # Relations
    project = relationship("Project", back_populates="project_libraries")
    snapshot = relationship("ProjectSnapshot", back_populates="project_libraries")
    library = relationship("Library", back_populates="project_libraries")


class LibraryDependency(Base):
    """
    라이브러리 의존성 계층 구조 (Adjacency List)
    parent_lib_id → child_lib_id 관계를 스냅샷 단위로 저장
    parent_lib_id = NULL 이면 직접 의존성 (루트)
    """
    __tablename__ = "library_dependencies"

    id = Column(Integer, primary_key=True, index=True)
    snapshot_id = Column(
        Integer,
        ForeignKey("project_snapshots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_lib_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=True,   # NULL = 직접 의존성(루트)
        index=True,
        comment="부모 라이브러리 ID (NULL=직접 의존성)",
    )
    child_lib_id = Column(
        Integer,
        ForeignKey("libraries.id"),
        nullable=False,
        index=True,
        comment="자식(전이) 라이브러리 ID",
    )
    depth = Column(Integer, nullable=False, default=0, comment="깊이 (0=직접, 1=1단계 전이, ...)")
    dependency_type = Column(String(50), nullable=True, comment="compile/runtime/test/optional")
    scope = Column(String(50), nullable=True, comment="direct/transitive")

    __table_args__ = (
        UniqueConstraint("snapshot_id", "parent_lib_id", "child_lib_id", name="uq_lib_dep"),
    )

    # Relations
    snapshot = relationship("ProjectSnapshot")
    parent_lib = relationship("Library", foreign_keys=[parent_lib_id], back_populates="dep_as_parent")
    child_lib = relationship("Library", foreign_keys=[child_lib_id], back_populates="dep_as_child")
