"""
Service A - repositories API (라이브러리 목록 조회)
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from common.models import Library, ProjectLibrary, Project
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.api.repositories")
router = APIRouter()


class LibraryResponse(BaseModel):
    id: int
    name: str
    version: str
    ecosystem: str
    hash_key: str
    cpe_uri: Optional[str]
    purl: Optional[str]

    class Config:
        from_attributes = True


@router.get("/projects/{project_id}/libraries")
async def get_project_libraries(
    project_id: int,
    ecosystem: Optional[str] = None,
    is_direct: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """프로젝트의 최신 스냅샷 기준 라이브러리 목록 조회"""
    from common.models import ProjectSnapshot
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")

    # 최신 완료된 스냅샷 조회
    latest_snapshot = (
        db.query(ProjectSnapshot)
        .filter(ProjectSnapshot.project_id == project_id, ProjectSnapshot.status == "done")
        .order_by(ProjectSnapshot.created_at.desc())
        .first()
    )
    if not latest_snapshot:
        return {"project_id": project_id, "total": 0, "items": []}

    query = (
        db.query(Library, ProjectLibrary)
        .join(ProjectLibrary, Library.id == ProjectLibrary.library_id)
        .filter(ProjectLibrary.snapshot_id == latest_snapshot.id)
    )
    if ecosystem:
        query = query.filter(Library.ecosystem == ecosystem)
    if is_direct is not None:
        query = query.filter(ProjectLibrary.is_direct == is_direct)

    total = query.count()
    results = query.offset(skip).limit(limit).all()

    items = []
    for lib, proj_lib in results:
        items.append({
            **LibraryResponse.model_validate(lib).model_dump(),
            "is_direct": proj_lib.is_direct,
            "source_file": proj_lib.source_file,
        })

    return {
        "project_id": project_id,
        "snapshot_id": latest_snapshot.id,
        "commit_hash": latest_snapshot.commit_hash,
        "total": total,
        "items": items,
    }
