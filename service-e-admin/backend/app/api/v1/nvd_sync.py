"""
Service E Backend - NVD 동기화 현황/트리거 API (REQ-E-004-6,7)
Service B로 프록시
"""
from fastapi import APIRouter, Depends, HTTPException
import httpx

from app.config import settings
from app.dependencies import get_current_user, require_admin
from common.models import User

router = APIRouter()


@router.get("/status", summary="NVD 동기화 현황 조회 (REQ-E-004-6)")
async def get_nvd_sync_status(current_user: User = Depends(get_current_user)):
    """NVD 동기화 현황 조회 (Service B 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.service_b_url}/api/v1/nvd/sync/status")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="NVD 동기화 서비스에 연결할 수 없습니다.")


@router.get("/history", summary="NVD 동기화 이력 조회")
async def get_nvd_sync_history(
    skip: int = 0,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    """NVD 동기화 이력 조회 (Service B 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.service_b_url}/api/v1/nvd/sync/history",
                params={"skip": skip, "limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="NVD 동기화 서비스에 연결할 수 없습니다.")


@router.post("/trigger/full", status_code=202, summary="전체 동기화 수동 트리거 (REQ-E-004-7)")
async def trigger_full_sync(current_user: User = Depends(require_admin)):
    """NVD 전체 동기화 수동 트리거 (Service B 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{settings.service_b_url}/api/v1/nvd/sync/full")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="NVD 동기화 서비스에 연결할 수 없습니다.")


@router.post("/trigger/incremental", status_code=202, summary="증분 동기화 수동 트리거 (REQ-E-004-7)")
async def trigger_incremental_sync(current_user: User = Depends(require_admin)):
    """NVD 증분 동기화 수동 트리거 (Service B 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{settings.service_b_url}/api/v1/nvd/sync/incremental")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="NVD 동기화 서비스에 연결할 수 없습니다.")
