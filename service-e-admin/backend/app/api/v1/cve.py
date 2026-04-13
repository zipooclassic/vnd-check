"""
Service E Backend - NVD CVE 독립 조회/관리 API (REQ-E-004)
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from app.dependencies import get_current_user, require_security_or_admin
from common.models import CVEEntry, CVEAdminNote, CVESeverity, User
from common.utils.logger import get_logger

logger = get_logger("vnd-admin-api.api.cve")
router = APIRouter()


class CVEAdminNoteCreate(BaseModel):
    title: str
    content: str


class CVEAdminNoteResponse(BaseModel):
    id: int
    cve_id: str
    title: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class CVEListItem(BaseModel):
    cve_id: str
    description: Optional[str]
    cvss_v3_score: Optional[float]
    severity: Optional[CVESeverity]
    published_date: Optional[datetime]
    last_modified_date: Optional[datetime]
    has_admin_note: bool = False

    class Config:
        from_attributes = True


@router.get("", summary="CVE 목록 조회 (REQ-E-004-1,2)")
async def list_cves(
    search: Optional[str] = None,
    severity: Optional[CVESeverity] = None,
    cvss_min: Optional[float] = None,
    cvss_max: Optional[float] = None,
    pub_start: Optional[datetime] = None,
    pub_end: Optional[datetime] = None,
    has_admin_note: Optional[bool] = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """CVE 목록 조회 - 검색/필터/페이징 (REQ-E-004-1, REQ-E-004-2)"""
    query = db.query(CVEEntry)

    if search:
        query = query.filter(
            or_(
                CVEEntry.cve_id.ilike(f"%{search}%"),
                CVEEntry.description.ilike(f"%{search}%"),
            )
        )
    if severity:
        query = query.filter(CVEEntry.severity == severity)
    if cvss_min is not None:
        query = query.filter(CVEEntry.cvss_v3_score >= cvss_min)
    if cvss_max is not None:
        query = query.filter(CVEEntry.cvss_v3_score <= cvss_max)
    if pub_start:
        query = query.filter(CVEEntry.published_date >= pub_start)
    if pub_end:
        query = query.filter(CVEEntry.published_date <= pub_end)
    if has_admin_note is True:
        query = query.filter(CVEEntry.admin_notes.any())
    elif has_admin_note is False:
        query = query.filter(~CVEEntry.admin_notes.any())

    total = query.count()
    items = query.order_by(CVEEntry.published_date.desc()).offset(skip).limit(limit).all()

    result = []
    for cve in items:
        result.append({
            "cve_id": cve.cve_id,
            "description": cve.description,
            "cvss_v3_score": cve.cvss_v3_score,
            "severity": cve.severity,
            "published_date": cve.published_date,
            "last_modified_date": cve.last_modified_date,
            "has_admin_note": len(cve.admin_notes) > 0,
        })

    return {"total": total, "items": result}


@router.get("/{cve_id}", summary="CVE 상세 조회 (REQ-E-004-3)")
async def get_cve(
    cve_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """CVE 상세 조회 - 설명, CVSS, CWE, CPE, 참조 URL, 관리자 조치법 통합 (REQ-E-004-3,5)"""
    cve = db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id.upper()).first()
    if not cve:
        raise HTTPException(status_code=404, detail=f"CVE를 찾을 수 없습니다: {cve_id}")

    # 영향 프로젝트 역방향 조회 (REQ-E-004-8)
    from common.models import VulnerabilityResult, Project
    affected_projects = (
        db.query(Project.id, Project.name)
        .join(VulnerabilityResult, VulnerabilityResult.project_id == Project.id)
        .filter(VulnerabilityResult.cve_id == cve_id.upper())
        .distinct()
        .all()
    )

    return {
        "cve_id": cve.cve_id,
        "description": cve.description,
        "cvss_v3_score": cve.cvss_v3_score,
        "cvss_v3_vector": cve.cvss_v3_vector,
        "cvss_v4_score": cve.cvss_v4_score,
        "cvss_v4_vector": cve.cvss_v4_vector,
        "severity": cve.severity,
        "cwe_ids": cve.cwe_ids,
        "reference_urls": cve.reference_urls,
        "published_date": cve.published_date,
        "last_modified_date": cve.last_modified_date,
        "nvd_status": cve.nvd_status,
        "cpe_matches": [
            {
                "cpe_uri": m.cpe_uri,
                "version_start_including": m.version_start_including,
                "version_end_excluding": m.version_end_excluding,
            }
            for m in cve.cpe_matches
        ],
        "admin_notes": [
            {"id": n.id, "title": n.title, "content": n.content, "created_at": n.created_at}
            for n in cve.admin_notes
        ],
        "affected_projects": [
            {"id": p.id, "name": p.name} for p in affected_projects
        ],
    }


@router.post("/{cve_id}/admin-notes", response_model=CVEAdminNoteResponse, status_code=201,
             summary="CVE 조치법 등록 (REQ-E-004-4)")
async def add_cve_admin_note(
    cve_id: str,
    data: CVEAdminNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """CVE 단위 관리자 조치법 등록 (REQ-E-004-4)"""
    cve = db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id.upper()).first()
    if not cve:
        raise HTTPException(status_code=404, detail=f"CVE를 찾을 수 없습니다: {cve_id}")

    note = CVEAdminNote(
        cve_id=cve_id.upper(),
        title=data.title,
        content=data.content,
        author_id=current_user.id,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return CVEAdminNoteResponse.model_validate(note)


@router.put("/{cve_id}/admin-notes/{note_id}", response_model=CVEAdminNoteResponse,
            summary="CVE 조치법 수정 (REQ-E-004-4)")
async def update_cve_admin_note(
    cve_id: str,
    note_id: int,
    data: CVEAdminNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """CVE 단위 관리자 조치법 수정 (REQ-E-004-4)"""
    note = db.query(CVEAdminNote).filter(
        CVEAdminNote.id == note_id,
        CVEAdminNote.cve_id == cve_id.upper(),
    ).first()
    if not note:
        raise HTTPException(status_code=404, detail="조치법을 찾을 수 없습니다.")
    note.title = data.title
    note.content = data.content
    db.commit()
    db.refresh(note)
    return CVEAdminNoteResponse.model_validate(note)


@router.delete("/{cve_id}/admin-notes/{note_id}", status_code=204,
               summary="CVE 조치법 삭제 (REQ-E-004-4)")
async def delete_cve_admin_note(
    cve_id: str,
    note_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """CVE 단위 관리자 조치법 삭제 (REQ-E-004-4)"""
    note = db.query(CVEAdminNote).filter(
        CVEAdminNote.id == note_id,
        CVEAdminNote.cve_id == cve_id.upper(),
    ).first()
    if not note:
        raise HTTPException(status_code=404, detail="조치법을 찾을 수 없습니다.")
    db.delete(note)
    db.commit()
