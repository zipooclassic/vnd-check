"""
Service E Backend - 취약점 관리 API (프로젝트 기반 - REQ-E-003)
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime, date
import httpx

from app.database import get_db
from app.config import settings
from app.dependencies import get_current_user, require_security_or_admin
from common.models import VulnerabilityResult, VulnerabilityStatus, VulnerabilityAdminNote, User, CVESeverity
from common.utils.logger import get_logger

logger = get_logger("vnd-admin-api.api.vulnerabilities")
router = APIRouter()


class VulnerabilityStatusUpdate(BaseModel):
    status: VulnerabilityStatus
    assignee_id: Optional[int] = None
    scheduled_date: Optional[date] = None
    comment: Optional[str] = None


class AdminNoteCreate(BaseModel):
    title: str
    content: str


class AdminNoteResponse(BaseModel):
    id: int
    title: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


@router.get("")
async def list_vulnerabilities(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    assignee_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """취약점 목록 조회 (Service C 프록시)"""
    try:
        params = {"skip": skip, "limit": limit}
        if project_id:
            params["project_id"] = project_id
        if status:
            params["status"] = status.lower()  # 대소문자 정규화 (DETECTED → detected)
        if severity:
            params["severity"] = severity.lower()  # 대소문자 정규화

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f"{settings.service_c_url}/api/v1/vulnerabilities", params=params)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        logger.error(f"Service C 조회 실패: {e}")
        raise HTTPException(status_code=503, detail="취약점 서비스에 연결할 수 없습니다.")


@router.get("/{vuln_id}")
async def get_vulnerability(
    vuln_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """취약점 상세 조회 (LLM 조치법 + 관리자 조치법 통합)"""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f"{settings.service_c_url}/api/v1/vulnerabilities/{vuln_id}")
            resp.raise_for_status()
            vuln_data = resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="취약점 서비스에 연결할 수 없습니다.")

    # 관리자 조치법 추가
    admin_notes = (
        db.query(VulnerabilityAdminNote)
        .filter(VulnerabilityAdminNote.vulnerability_id == vuln_id)
        .all()
    )
    vuln_data["admin_notes"] = [
        {"id": n.id, "title": n.title, "content": n.content, "created_at": n.created_at.isoformat()}
        for n in admin_notes
    ]
    return vuln_data


@router.patch("/{vuln_id}/status")
async def update_vulnerability_status(
    vuln_id: int,
    data: VulnerabilityStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """취약점 상태/담당자/예정일 변경"""
    vuln = db.query(VulnerabilityResult).filter(VulnerabilityResult.id == vuln_id).first()
    if not vuln:
        raise HTTPException(status_code=404, detail="취약점을 찾을 수 없습니다.")

    old_status = vuln.status
    vuln.status = data.status
    if data.assignee_id is not None:
        vuln.assignee_id = data.assignee_id
    if data.scheduled_date is not None:
        vuln.scheduled_date = data.scheduled_date
    if data.status == VulnerabilityStatus.RESOLVED:
        vuln.resolved_at = datetime.utcnow()

    # 변경 이력 저장
    from common.models import VulnerabilityAction
    action = VulnerabilityAction(
        vulnerability_id=vuln_id,
        action_type="status_change",
        from_value=old_status.value,
        to_value=data.status.value,
        comment=data.comment,
        actor_id=current_user.id,
    )
    db.add(action)
    db.commit()
    return {"message": "상태가 변경되었습니다.", "status": data.status.value}


@router.post("/{vuln_id}/admin-notes", response_model=AdminNoteResponse, status_code=201)
async def add_admin_note(
    vuln_id: int,
    data: AdminNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """관리자 조치법 등록 (REQ-E-003-6)"""
    vuln = db.query(VulnerabilityResult).filter(VulnerabilityResult.id == vuln_id).first()
    if not vuln:
        raise HTTPException(status_code=404, detail="취약점을 찾을 수 없습니다.")

    note = VulnerabilityAdminNote(
        vulnerability_id=vuln_id,
        title=data.title,
        content=data.content,
        author_id=current_user.id,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return AdminNoteResponse.model_validate(note)


@router.delete("/{vuln_id}/admin-notes/{note_id}", status_code=204)
async def delete_admin_note(
    vuln_id: int,
    note_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """관리자 조치법 삭제"""
    note = db.query(VulnerabilityAdminNote).filter(
        VulnerabilityAdminNote.id == note_id,
        VulnerabilityAdminNote.vulnerability_id == vuln_id,
    ).first()
    if not note:
        raise HTTPException(status_code=404, detail="조치법을 찾을 수 없습니다.")
    db.delete(note)
    db.commit()


@router.post("/{vuln_id}/llm-advice/generate", status_code=202)
async def request_llm_advice(
    vuln_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_security_or_admin),
):
    """LLM 조치법 생성 요청"""
    vuln = db.query(VulnerabilityResult).filter(VulnerabilityResult.id == vuln_id).first()
    if not vuln:
        raise HTTPException(status_code=404, detail="취약점을 찾을 수 없습니다.")

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{settings.service_d_url}/api/v1/advice/generate",
                json={
                    "vulnerability_id": vuln_id,
                    "cve_id": vuln.cve_id,
                    "library_name": vuln.library.name if vuln.library else "",
                    "library_version": vuln.library.version if vuln.library else "",
                },
            )
        return {"message": "LLM 조치법 생성을 요청했습니다."}
    except Exception as e:
        raise HTTPException(status_code=503, detail="LLM 서비스에 연결할 수 없습니다.")
