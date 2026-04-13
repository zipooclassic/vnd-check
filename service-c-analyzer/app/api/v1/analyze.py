"""
Service C - 분석 트리거 API
"""
from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.database import get_db
from common.utils.logger import get_logger

logger = get_logger("vnd-analyzer.api.analyze")
router = APIRouter()


class AnalyzeRequest(BaseModel):
    project_id: int
    snapshot_id: Optional[int] = None


@router.post("")
async def trigger_analysis(
    data: AnalyzeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """특정 프로젝트 취약점 분석 트리거 (Service A에서 호출)"""
    background_tasks.add_task(_run_analysis, data.project_id, data.snapshot_id)
    return {"message": "분석을 시작했습니다.", "project_id": data.project_id}


@router.post("/all")
async def trigger_all_analysis(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """전체 프로젝트 재분석 트리거 (Service B NVD 업데이트 후 호출)"""
    background_tasks.add_task(_run_all_analysis)
    return {"message": "전체 프로젝트 재분석을 시작했습니다."}


async def _run_analysis(project_id: int, snapshot_id: Optional[int]):
    from app.database import SessionLocal
    from app.services.analyzer_service import AnalyzerService
    db = SessionLocal()
    try:
        await AnalyzerService(db).analyze_project(project_id, snapshot_id)
    except Exception as e:
        logger.error(f"분석 실패 (project_id={project_id}): {e}")
    finally:
        db.close()


async def _run_all_analysis():
    from app.database import SessionLocal
    from app.services.analyzer_service import AnalyzerService
    db = SessionLocal()
    try:
        await AnalyzerService(db).analyze_all_projects()
    except Exception as e:
        logger.error(f"전체 분석 실패: {e}")
    finally:
        db.close()
