"""
Service C - 취약점 조회 API
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from common.models import VulnerabilityResult, VulnerabilityStatus, CVESeverity
from common.utils.logger import get_logger

logger = get_logger("vnd-analyzer.api.vulnerabilities")
router = APIRouter()


class VulnerabilityListItem(BaseModel):
    id: int
    project_id: int
    cve_id: str
    library_name: str
    library_version: str
    library_ecosystem: str
    cvss_v3_score: Optional[float]
    severity: Optional[CVESeverity]
    status: VulnerabilityStatus
    analyzed_at: datetime

    class Config:
        from_attributes = True


@router.get("")
async def list_vulnerabilities(
    project_id: Optional[int] = None,
    status: Optional[VulnerabilityStatus] = None,
    severity: Optional[CVESeverity] = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """취약점 목록 조회"""
    from common.models import Library, CVEEntry
    query = (
        db.query(VulnerabilityResult, Library, CVEEntry)
        .join(Library, VulnerabilityResult.library_id == Library.id)
        .join(CVEEntry, VulnerabilityResult.cve_id == CVEEntry.cve_id)
    )
    if project_id:
        query = query.filter(VulnerabilityResult.project_id == project_id)
    if status:
        query = query.filter(VulnerabilityResult.status == status)
    if severity:
        query = query.filter(CVEEntry.severity == severity)

    total = query.count()
    results = query.order_by(CVEEntry.cvss_v3_score.desc()).offset(skip).limit(limit).all()

    items = []
    for vuln, lib, cve in results:
        items.append({
            "id": vuln.id,
            "project_id": vuln.project_id,
            "cve_id": vuln.cve_id,
            "library_name": lib.name,
            "library_version": lib.version,
            "library_ecosystem": lib.ecosystem,
            "cvss_v3_score": cve.cvss_v3_score,
            "severity": cve.severity,
            "status": vuln.status,
            "analyzed_at": vuln.analyzed_at,
        })

    return {"total": total, "items": items}


@router.get("/{vuln_id}")
async def get_vulnerability(vuln_id: int, db: Session = Depends(get_db)):
    """취약점 상세 조회"""
    from common.models import Library, CVEEntry
    result = (
        db.query(VulnerabilityResult, Library, CVEEntry)
        .join(Library, VulnerabilityResult.library_id == Library.id)
        .join(CVEEntry, VulnerabilityResult.cve_id == CVEEntry.cve_id)
        .filter(VulnerabilityResult.id == vuln_id)
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="취약점을 찾을 수 없습니다.")

    vuln, lib, cve = result
    return {
        "id": vuln.id,
        "project_id": vuln.project_id,
        "cve_id": vuln.cve_id,
        "status": vuln.status,
        "assignee_id": vuln.assignee_id,
        "scheduled_date": vuln.scheduled_date,
        "analyzed_at": vuln.analyzed_at,
        "library": {"name": lib.name, "version": lib.version, "ecosystem": lib.ecosystem},
        "cve": {
            "cve_id": cve.cve_id,
            "description": cve.description,
            "cvss_v3_score": cve.cvss_v3_score,
            "severity": cve.severity,
            "published_date": cve.published_date,
        },
        "llm_advice": vuln.llm_advice.content if vuln.llm_advice else None,
        "admin_notes": [{"title": n.title, "content": n.content} for n in vuln.admin_notes],
    }
