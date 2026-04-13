"""
Service B - NVD 동기화 관리 API
"""
from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from common.models import NVDSyncHistory, NVDSyncStatus
from common.utils.logger import get_logger

logger = get_logger("vnd-nvd-sync.api.nvd")
router = APIRouter()

_sync_running = False  # 중복 실행 방지


class SyncHistoryResponse(BaseModel):
    id: int
    sync_type: str
    status: NVDSyncStatus
    started_at: datetime
    completed_at: Optional[datetime]
    total_fetched: int
    total_inserted: int
    total_updated: int
    error_message: Optional[str]
    sync_from_date: Optional[datetime]
    sync_to_date: Optional[datetime]

    class Config:
        from_attributes = True


@router.post("/sync/full", status_code=202)
async def trigger_full_sync(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """전체 동기화 수동 트리거"""
    global _sync_running
    if _sync_running:
        raise HTTPException(status_code=409, detail="동기화가 이미 실행 중입니다.")
    background_tasks.add_task(_run_full_sync)
    return {"message": "전체 동기화를 시작했습니다."}


@router.post("/sync/incremental", status_code=202)
async def trigger_incremental_sync(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """증분 동기화 수동 트리거"""
    global _sync_running
    if _sync_running:
        raise HTTPException(status_code=409, detail="동기화가 이미 실행 중입니다.")
    background_tasks.add_task(_run_incremental_sync)
    return {"message": "증분 동기화를 시작했습니다."}


@router.get("/sync/status")
async def get_sync_status(db: Session = Depends(get_db)):
    """현재 동기화 상태 및 최근 이력 조회"""
    latest = (
        db.query(NVDSyncHistory)
        .order_by(NVDSyncHistory.started_at.desc())
        .first()
    )
    total_cves = db.execute(
        __import__("sqlalchemy").text("SELECT COUNT(*) FROM cve_entries")
    ).scalar()

    return {
        "is_running": _sync_running,
        "total_cves_in_db": total_cves,
        "latest_sync": SyncHistoryResponse.model_validate(latest).model_dump() if latest else None,
    }


@router.get("/sync/history")
async def get_sync_history(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """동기화 이력 목록 조회"""
    total = db.query(NVDSyncHistory).count()
    items = (
        db.query(NVDSyncHistory)
        .order_by(NVDSyncHistory.started_at.desc())
        .offset(skip).limit(limit).all()
    )
    return {"total": total, "items": [SyncHistoryResponse.model_validate(i).model_dump() for i in items]}


async def _run_full_sync():
    global _sync_running
    from app.database import SessionLocal
    from app.services.nvd_sync_service import NVDSyncService
    _sync_running = True
    db = SessionLocal()
    try:
        await NVDSyncService(db).run_full_sync()
    except Exception as e:
        logger.error(f"전체 동기화 실패: {e}")
    finally:
        _sync_running = False
        db.close()


async def _run_incremental_sync():
    global _sync_running
    from app.database import SessionLocal
    from app.services.nvd_sync_service import NVDSyncService
    _sync_running = True
    db = SessionLocal()
    try:
        await NVDSyncService(db).run_incremental_sync()
    except Exception as e:
        logger.error(f"증분 동기화 실패: {e}")
    finally:
        _sync_running = False
        db.close()
