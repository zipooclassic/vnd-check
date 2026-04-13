"""
Service A - 프로젝트 관리 API
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Set
from pydantic import BaseModel, HttpUrl
from datetime import datetime
from collections import defaultdict

from app.database import get_db
from common.models import Project, ProjectSnapshot, Library, ProjectLibrary, RepositoryType
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.api.projects")
router = APIRouter()


# ── Pydantic 스키마 ──────────────────────────────────────────

class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    repo_type: RepositoryType
    repo_url: str
    repo_owner: Optional[str] = None  # 미입력 시 repo_url에서 자동 파싱
    repo_name: Optional[str] = None   # 미입력 시 repo_url에서 자동 파싱
    branch: str = "main"
    auto_analyze: bool = True
    webhook_secret: Optional[str] = None
    api_key_id: Optional[int] = None  # 사용할 API Key ID (GitHub/GitLab 토큰)


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    branch: Optional[str] = None
    auto_analyze: Optional[bool] = None
    is_active: Optional[bool] = None


class ProjectResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    repo_type: RepositoryType
    repo_url: str
    repo_owner: str
    repo_name: str
    branch: str
    is_active: bool
    auto_analyze: bool
    api_key_id: Optional[int]
    last_analyzed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProjectListResponse(BaseModel):
    total: int
    items: List[ProjectResponse]


# ── API 엔드포인트 ──────────────────────────────────────────

@router.get("", response_model=ProjectListResponse)
async def list_projects(
    skip: int = 0,
    limit: int = 20,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    """프로젝트 목록 조회"""
    query = db.query(Project)
    if search:
        query = query.filter(
            Project.name.ilike(f"%{search}%") |
            Project.repo_owner.ilike(f"%{search}%") |
            Project.repo_name.ilike(f"%{search}%")
        )
    if is_active is not None:
        query = query.filter(Project.is_active == is_active)

    total = query.count()
    items = query.order_by(Project.created_at.desc()).offset(skip).limit(limit).all()
    return ProjectListResponse(total=total, items=items)


def _parse_repo_url(url: str):
    """repo_url에서 owner, name 자동 파싱
    예) https://github.com/org/repo → ('org', 'repo')
        https://github.com/org/repo.git → ('org', 'repo')
    """
    try:
        parts = url.rstrip("/").rstrip(".git").split("/")
        return parts[-2], parts[-1]
    except Exception:
        return "", ""


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    data: ProjectCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """프로젝트 등록"""
    # repo_owner, repo_name이 없으면 repo_url에서 자동 파싱
    repo_owner = data.repo_owner
    repo_name = data.repo_name
    if not repo_owner or not repo_name:
        repo_owner, repo_name = _parse_repo_url(data.repo_url)
    if not repo_owner or not repo_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="repo_url에서 owner/repo를 파싱할 수 없습니다. repo_owner, repo_name을 직접 입력해주세요."
        )

    # 중복 확인
    existing = db.query(Project).filter(
        Project.repo_owner == repo_owner,
        Project.repo_name == repo_name,
        Project.repo_type == data.repo_type,
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"이미 등록된 저장소입니다: {repo_owner}/{repo_name}"
        )

    project_data = data.model_dump(exclude={"repo_owner", "repo_name"})
    project = Project(**project_data, repo_owner=repo_owner, repo_name=repo_name)
    db.add(project)
    db.commit()
    db.refresh(project)

    logger.info(f"프로젝트 등록: {project.name} ({project.repo_owner}/{project.repo_name})")

    # 백그라운드에서 초기 분석 실행
    if data.auto_analyze:
        background_tasks.add_task(_trigger_initial_analysis, project.id)

    return project


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project_id: int, db: Session = Depends(get_db)):
    """프로젝트 상세 조회"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
    return project


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    data: ProjectUpdate,
    db: Session = Depends(get_db),
):
    """프로젝트 수정"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    for field, value in data.model_dump(exclude_none=True).items():
        setattr(project, field, value)

    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: int, db: Session = Depends(get_db)):
    """프로젝트 삭제"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
    db.delete(project)
    db.commit()


@router.post("/{project_id}/analyze", status_code=status.HTTP_202_ACCEPTED)
async def trigger_analysis(
    project_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """수동 분석 트리거"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    background_tasks.add_task(_trigger_initial_analysis, project_id)
    return {"message": f"프로젝트 '{project.name}' 분석을 시작했습니다.", "project_id": project_id}


@router.get("/{project_id}/snapshots")
async def get_snapshots(
    project_id: int,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """스냅샷 이력 조회"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    snapshots = (
        db.query(ProjectSnapshot)
        .filter(ProjectSnapshot.project_id == project_id)
        .order_by(ProjectSnapshot.created_at.desc())
        .offset(skip).limit(limit).all()
    )
    return {"project_id": project_id, "snapshots": snapshots}


# ── 내부 함수 ──────────────────────────────────────────

async def _trigger_initial_analysis(project_id: int):
    """초기 분석 트리거 (백그라운드)"""
    from app.services.collector_service import CollectorService
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        service = CollectorService(db)
        await service.analyze_project(project_id)
    except Exception as e:
        logger.error(f"프로젝트 {project_id} 초기 분석 실패: {e}")
    finally:
        db.close()


@router.get("/{project_id}/libraries")
async def get_project_libraries(
    project_id: int,
    snapshot_id: Optional[int] = None,
    ecosystem: Optional[str] = None,
    is_direct: Optional[bool] = None,
    skip: int = 0,
    limit: int = 500,
    db: Session = Depends(get_db),
):
    """프로젝트 라이브러리 목록 조회 (최신 스냅샷 기준 또는 특정 스냅샷)"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    # 스냅샷 결정
    if snapshot_id:
        snapshot = db.query(ProjectSnapshot).filter(
            ProjectSnapshot.id == snapshot_id,
            ProjectSnapshot.project_id == project_id,
        ).first()
    else:
        snapshot = (
            db.query(ProjectSnapshot)
            .filter(
                ProjectSnapshot.project_id == project_id,
                ProjectSnapshot.status == "done",
            )
            .order_by(ProjectSnapshot.created_at.desc())
            .first()
        )

    if not snapshot:
        return {
            "project_id": project_id,
            "project_name": project.name,
            "snapshot": None,
            "total": 0,
            "items": [],
        }

    # 라이브러리 쿼리
    query = (
        db.query(ProjectLibrary, Library)
        .join(Library, ProjectLibrary.library_id == Library.id)
        .filter(ProjectLibrary.snapshot_id == snapshot.id)
    )
    if ecosystem:
        query = query.filter(Library.ecosystem == ecosystem)
    if is_direct is not None:
        query = query.filter(ProjectLibrary.is_direct == is_direct)

    total = query.count()
    rows = query.offset(skip).limit(limit).all()

    items = [
        {
            "id": pl.id,
            "library_id": lib.id,
            "name": lib.name,
            "version": lib.version,
            "ecosystem": lib.ecosystem,
            "purl": lib.purl,
            "cpe_uri": lib.cpe_uri,
            "is_direct": pl.is_direct,
            "source_file": pl.source_file,
            "dependency_path": pl.dependency_path,
        }
        for pl, lib in rows
    ]

    return {
        "project_id": project_id,
        "project_name": project.name,
        "snapshot": {
            "id": snapshot.id,
            "commit_hash": snapshot.commit_hash,
            "commit_message": snapshot.commit_message,
            "library_count": snapshot.library_count,
            "status": snapshot.status,
            "created_at": snapshot.created_at.isoformat() if snapshot.created_at else None,
        },
        "total": total,
        "items": items,
    }


@router.get("/{project_id}/libraries/tree")
async def get_project_library_tree(
    project_id: int,
    snapshot_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """
    프로젝트 라이브러리 계층(Hierarchy) 트리 조회
    직접 의존성 → 전이 의존성 계층 구조를 반환.
    취약점이 확인된 라이브러리는 is_vulnerable=True, cve_ids/severity 포함.
    """
    from common.models import LibraryDependency, VulnerabilityResult

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    # 스냅샷 결정
    if snapshot_id:
        snapshot = db.query(ProjectSnapshot).filter(
            ProjectSnapshot.id == snapshot_id,
            ProjectSnapshot.project_id == project_id,
        ).first()
    else:
        snapshot = (
            db.query(ProjectSnapshot)
            .filter(
                ProjectSnapshot.project_id == project_id,
                ProjectSnapshot.status == "done",
            )
            .order_by(ProjectSnapshot.created_at.desc())
            .first()
        )

    if not snapshot:
        return {
            "project_id": project_id,
            "project_name": project.name,
            "snapshot": None,
            "tree": [],
            "flat": [],
        }

    # ── 취약점 정보 사전 로딩 ─────────────────────────────────
    # library_id → [{cve_id, severity, status}, ...]
    vuln_rows = (
        db.query(VulnerabilityResult)
        .filter(
            VulnerabilityResult.project_id == project_id,
            VulnerabilityResult.snapshot_id == snapshot.id,
        )
        .all()
    )
    # library_id → list of {cve_id, severity, status}
    vuln_map: Dict[int, List[dict]] = defaultdict(list)
    for vr in vuln_rows:
        severity = None
        try:
            severity = vr.cve.severity.value if vr.cve and vr.cve.severity else None
        except Exception:
            pass
        vuln_map[vr.library_id].append({
            "cve_id": vr.cve_id,
            "severity": severity,
            "status": vr.status.value if vr.status else "detected",
        })

    # 직접 의존성(루트) 목록
    direct_rows = (
        db.query(ProjectLibrary, Library)
        .join(Library, ProjectLibrary.library_id == Library.id)
        .filter(
            ProjectLibrary.snapshot_id == snapshot.id,
            ProjectLibrary.is_direct == True,
        )
        .all()
    )

    # library_dependencies 전체 로딩 (snapshot 단위)
    dep_rows = (
        db.query(LibraryDependency)
        .filter(LibraryDependency.snapshot_id == snapshot.id)
        .all()
    )

    # parent_lib_id → [child LibraryDependency] 인덱스 구성
    children_map: Dict[int, list] = defaultdict(list)
    for dep in dep_rows:
        children_map[dep.parent_lib_id].append(dep)

    # Library id → Library 객체 캐시 (bulk 조회)
    all_lib_ids: Set[int] = set()
    for dep in dep_rows:
        if dep.parent_lib_id:
            all_lib_ids.add(dep.parent_lib_id)
        if dep.child_lib_id:
            all_lib_ids.add(dep.child_lib_id)
    lib_cache: Dict[int, Library] = {}
    if all_lib_ids:
        for lib_obj in db.query(Library).filter(Library.id.in_(all_lib_ids)).all():
            lib_cache[lib_obj.id] = lib_obj

    def build_node(lib: Library, depth: int, dep_type: str = "compile") -> dict:
        """재귀적으로 트리 노드 구성 (취약점 정보 포함)"""
        cve_list = vuln_map.get(lib.id, [])
        children_deps = children_map.get(lib.id, [])
        children_nodes = []
        for c_dep in children_deps:
            c_lib = lib_cache.get(c_dep.child_lib_id)
            if c_lib:
                children_nodes.append(
                    build_node(c_lib, depth + 1, c_dep.dependency_type or "compile")
                )
        return {
            "library_id": lib.id,
            "name": lib.name,
            "version": lib.version,
            "ecosystem": lib.ecosystem,
            "purl": lib.purl,
            "depth": depth,
            "dependency_type": dep_type,
            "is_vulnerable": len(cve_list) > 0,
            "vulnerabilities": cve_list,   # [{cve_id, severity, status}]
            "children": children_nodes,
        }

    # 트리 구성
    tree = []
    flat_set: set = set()
    flat = []

    for pl, lib in direct_rows:
        node = build_node(lib, 0, "direct")
        tree.append(node)

    # flat 목록 (전체 라이브러리, 중복 제거)
    def collect_flat(node: dict):
        key = (node["name"], node["version"], node["ecosystem"])
        if key not in flat_set:
            flat_set.add(key)
            flat.append({
                "library_id": node["library_id"],
                "name": node["name"],
                "version": node["version"],
                "ecosystem": node["ecosystem"],
                "purl": node["purl"],
                "depth": node["depth"],
                "is_direct": node["depth"] == 0,
                "is_vulnerable": node["is_vulnerable"],
                "vulnerabilities": node["vulnerabilities"],
            })
        for child in node.get("children", []):
            collect_flat(child)

    for node in tree:
        collect_flat(node)

    # 취약 라이브러리 수 집계
    vuln_node_count = sum(1 for item in flat if item["is_vulnerable"])

    return {
        "project_id": project_id,
        "project_name": project.name,
        "snapshot": {
            "id": snapshot.id,
            "commit_hash": snapshot.commit_hash,
            "library_count": snapshot.library_count,
            "status": snapshot.status,
            "created_at": snapshot.created_at.isoformat() if snapshot.created_at else None,
        },
        "tree": tree,
        "flat": flat,
        "total_direct": len(tree),
        "total_flat": len(flat),
        "total_vulnerable": vuln_node_count,
    }


@router.get("/{project_id}/libraries/{lib_id}/dependents")
async def get_library_dependents(
    project_id: int,
    lib_id: int,
    snapshot_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    """
    역추적 API: 특정 라이브러리를 참조하는 부모 의존성 체인 조회
    "이 취약 라이브러리를 누가 포함하고 있나?" 를 추적할 때 사용.
    직접 의존성(루트)까지 역방향 경로를 모두 반환.
    """
    from common.models import LibraryDependency

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    target_lib = db.query(Library).filter(Library.id == lib_id).first()
    if not target_lib:
        raise HTTPException(status_code=404, detail="라이브러리를 찾을 수 없습니다.")

    # 스냅샷 결정
    if snapshot_id:
        snapshot = db.query(ProjectSnapshot).filter(
            ProjectSnapshot.id == snapshot_id,
            ProjectSnapshot.project_id == project_id,
        ).first()
    else:
        snapshot = (
            db.query(ProjectSnapshot)
            .filter(
                ProjectSnapshot.project_id == project_id,
                ProjectSnapshot.status == "done",
            )
            .order_by(ProjectSnapshot.created_at.desc())
            .first()
        )

    if not snapshot:
        raise HTTPException(status_code=404, detail="분석 스냅샷이 없습니다.")

    # child_lib_id → [parent_lib_id, ...] 역방향 인덱스 구성
    dep_rows = (
        db.query(LibraryDependency)
        .filter(LibraryDependency.snapshot_id == snapshot.id)
        .all()
    )
    parent_map: Dict[int, List[int]] = defaultdict(list)
    for dep in dep_rows:
        if dep.parent_lib_id is not None:
            parent_map[dep.child_lib_id].append(dep.parent_lib_id)

    # 직접 의존성(루트) 라이브러리 ID 세트
    direct_lib_ids: Set[int] = set()
    for pl_row in (
        db.query(ProjectLibrary)
        .filter(
            ProjectLibrary.snapshot_id == snapshot.id,
            ProjectLibrary.is_direct == True,
        )
        .all()
    ):
        direct_lib_ids.add(pl_row.library_id)

    # Library 캐시
    all_ids: Set[int] = set()
    for dep in dep_rows:
        if dep.parent_lib_id:
            all_ids.add(dep.parent_lib_id)
        if dep.child_lib_id:
            all_ids.add(dep.child_lib_id)
    lib_cache: Dict[int, Library] = {}
    for lib_obj in db.query(Library).filter(Library.id.in_(all_ids)).all():
        lib_cache[lib_obj.id] = lib_obj

    def lib_to_dict(lib: Library, is_direct: bool = False) -> dict:
        return {
            "library_id": lib.id,
            "name": lib.name,
            "version": lib.version,
            "ecosystem": lib.ecosystem,
            "purl": lib.purl,
            "is_direct": is_direct,
        }

    # BFS로 역방향 경로 탐색 (여러 경로 모두 수집)
    # 반환: [{path: [루트→...→target], depth: N}]
    paths: List[dict] = []
    visited_paths: Set[tuple] = set()

    # BFS 큐: (current_lib_id, path_so_far)
    queue = [(lib_id, [lib_id])]

    while queue:
        next_queue = []
        for cur_id, path in queue:
            parents = parent_map.get(cur_id, [])
            if not parents:
                # 루트에 도달 (직접 의존성이거나 parent 없음)
                ordered_path = list(reversed(path))
                path_key = tuple(ordered_path)
                if path_key not in visited_paths:
                    visited_paths.add(path_key)
                    path_libs = []
                    for pid in ordered_path:
                        lib_obj = lib_cache.get(pid)
                        if pid == lib_id:
                            lib_obj = target_lib
                        if lib_obj:
                            path_libs.append(
                                lib_to_dict(lib_obj, is_direct=(pid in direct_lib_ids))
                            )
                    paths.append({
                        "path": path_libs,
                        "depth": len(path_libs) - 1,
                    })
            else:
                for parent_id in parents:
                    if parent_id not in path:  # 순환 방지
                        next_queue.append((parent_id, path + [parent_id]))
        queue = next_queue
        if len(paths) > 50:  # 최대 경로 50개 제한
            break

    # 직접 참조하는 부모 목록 (depth=1 직접 부모)
    direct_parents = []
    for parent_id in parent_map.get(lib_id, []):
        lib_obj = lib_cache.get(parent_id)
        if lib_obj:
            direct_parents.append(lib_to_dict(lib_obj, is_direct=(parent_id in direct_lib_ids)))

    return {
        "project_id": project_id,
        "project_name": project.name,
        "snapshot_id": snapshot.id,
        "target": lib_to_dict(target_lib, is_direct=(lib_id in direct_lib_ids)),
        "direct_parents": direct_parents,
        "paths_to_root": paths,
        "total_paths": len(paths),
    }
