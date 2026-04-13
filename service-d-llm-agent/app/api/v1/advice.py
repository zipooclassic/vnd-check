"""
Service D - LLM 조치법 생성 API
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.database import get_db
from common.utils.logger import get_logger

logger = get_logger("vnd-llm-agent.api.advice")
router = APIRouter()


class AdviceRequest(BaseModel):
    vulnerability_id: int
    cve_id: str
    library_name: str
    library_version: str
    ecosystem: str = ""


class AdviceResponse(BaseModel):
    vulnerability_id: int
    llm_provider: str
    llm_model: str
    content: str

    class Config:
        from_attributes = True


@router.post("/generate", status_code=202)
async def generate_advice(
    data: AdviceRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """LLM 조치법 생성 요청 (비동기)"""
    background_tasks.add_task(
        _generate_advice_task,
        data.vulnerability_id,
        data.cve_id,
        data.library_name,
        data.library_version,
        data.ecosystem,
    )
    return {"message": "조치법 생성을 시작했습니다.", "vulnerability_id": data.vulnerability_id}


@router.post("/generate/sync")
async def generate_advice_sync(
    data: AdviceRequest,
    db: Session = Depends(get_db),
):
    """LLM 조치법 생성 요청 (동기 - 즉시 결과 반환)"""
    from app.services.llm_service import LLMService
    service = LLMService(db)
    advice = await service.generate_advice(
        vulnerability_id=data.vulnerability_id,
        cve_id=data.cve_id,
        library_name=data.library_name,
        library_version=data.library_version,
        ecosystem=data.ecosystem,
    )
    if not advice:
        raise HTTPException(status_code=500, detail="조치법 생성에 실패했습니다.")
    return AdviceResponse.model_validate(advice)


@router.get("/{vulnerability_id}")
async def get_advice(vulnerability_id: int, db: Session = Depends(get_db)):
    """취약점 ID로 LLM 조치법 조회"""
    from common.models import VulnerabilityLLMAdvice
    advice = (
        db.query(VulnerabilityLLMAdvice)
        .filter(VulnerabilityLLMAdvice.vulnerability_id == vulnerability_id)
        .first()
    )
    if not advice:
        raise HTTPException(status_code=404, detail="조치법을 찾을 수 없습니다.")
    return AdviceResponse.model_validate(advice)


async def _generate_advice_task(
    vulnerability_id: int,
    cve_id: str,
    library_name: str,
    library_version: str,
    ecosystem: str,
):
    from app.database import SessionLocal
    from app.services.llm_service import LLMService
    db = SessionLocal()
    try:
        await LLMService(db).generate_advice(
            vulnerability_id=vulnerability_id,
            cve_id=cve_id,
            library_name=library_name,
            library_version=library_version,
            ecosystem=ecosystem,
        )
    except Exception as e:
        logger.error(f"LLM 조치법 생성 실패 (vuln_id={vulnerability_id}): {e}")
    finally:
        db.close()
