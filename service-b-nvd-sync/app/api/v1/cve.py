"""
Service B - CVE 조회 API
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from common.models import CVEEntry, CVECPEMatch, CVESeverity
from common.utils.logger import get_logger

logger = get_logger("vnd-nvd-sync.api.cve")
router = APIRouter()


class CVEListItem(BaseModel):
    cve_id: str
    description: Optional[str]
    cvss_v3_score: Optional[float]
    severity: Optional[CVESeverity]
    published_date: Optional[datetime]
    last_modified_date: Optional[datetime]

    class Config:
        from_attributes = True


class CVEDetail(CVEListItem):
    cvss_v3_vector: Optional[str]
    cvss_v4_score: Optional[float]
    cvss_v4_vector: Optional[str]
    cwe_ids: Optional[List[str]]
    reference_urls: Optional[List[str]]
    nvd_status: Optional[str]


@router.get("", response_model=dict)
async def list_cves(
    search: Optional[str] = None,
    severity: Optional[CVESeverity] = None,
    cvss_min: Optional[float] = None,
    cvss_max: Optional[float] = None,
    pub_start: Optional[datetime] = None,
    pub_end: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """CVE 목록 조회 (검색/필터/페이징)"""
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

    total = query.count()
    items = query.order_by(CVEEntry.published_date.desc()).offset(skip).limit(limit).all()

    return {
        "total": total,
        "items": [CVEListItem.model_validate(i).model_dump() for i in items],
    }


@router.get("/{cve_id}", response_model=CVEDetail)
async def get_cve(cve_id: str, db: Session = Depends(get_db)):
    """CVE 상세 조회"""
    cve = db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id.upper()).first()
    if not cve:
        raise HTTPException(status_code=404, detail=f"CVE를 찾을 수 없습니다: {cve_id}")
    return CVEDetail.model_validate(cve)


@router.get("/{cve_id}/cpe-matches")
async def get_cve_cpe_matches(cve_id: str, db: Session = Depends(get_db)):
    """CVE의 CPE 매핑 목록 조회"""
    cve = db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id.upper()).first()
    if not cve:
        raise HTTPException(status_code=404, detail=f"CVE를 찾을 수 없습니다: {cve_id}")

    matches = db.query(CVECPEMatch).filter(CVECPEMatch.cve_id == cve_id.upper()).all()
    return {
        "cve_id": cve_id,
        "total": len(matches),
        "items": [
            {
                "cpe_uri": m.cpe_uri,
                "version_start_including": m.version_start_including,
                "version_start_excluding": m.version_start_excluding,
                "version_end_including": m.version_end_including,
                "version_end_excluding": m.version_end_excluding,
            }
            for m in matches
        ],
    }
