"""
Service E Backend - 프로젝트 관리 API (Service A / Service C 프록시)
"""
from fastapi import APIRouter, Depends, HTTPException
import httpx

from app.config import settings
from app.dependencies import get_current_user, require_admin
from common.models import User

router = APIRouter()


@router.get("")
async def list_projects(
    skip: int = 0,
    limit: int = 20,
    search: str = None,
    current_user: User = Depends(get_current_user),
):
    """프로젝트 목록 조회 (Service A 프록시)"""
    try:
        params = {"skip": skip, "limit": limit}
        if search:
            params["search"] = search
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.service_a_url}/api/v1/projects", params=params)
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.post("", status_code=201)
async def create_project(
    data: dict,
    current_user: User = Depends(require_admin),
):
    """프로젝트 등록 (Service A 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{settings.service_a_url}/api/v1/projects", json=data)
            if resp.status_code == 422:
                raise HTTPException(status_code=422, detail=resp.json().get("detail"))
            resp.raise_for_status()
            return resp.json()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.get("/{project_id}")
async def get_project(project_id: int, current_user: User = Depends(get_current_user)):
    """프로젝트 상세 조회 (Service A 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.service_a_url}/api/v1/projects/{project_id}")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: int, current_user: User = Depends(require_admin)):
    """프로젝트 삭제 (Service A 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.delete(f"{settings.service_a_url}/api/v1/projects/{project_id}")
            resp.raise_for_status()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.post("/{project_id}/analyze", status_code=202)
async def trigger_dependency_analysis(project_id: int, current_user: User = Depends(get_current_user)):
    """의존성 분석 트리거 - 저장소에서 라이브러리 수집 (Service A 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(f"{settings.service_a_url}/api/v1/projects/{project_id}/analyze")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.post("/{project_id}/vuln-analyze", status_code=202)
async def trigger_vuln_analysis(project_id: int, current_user: User = Depends(get_current_user)):
    """취약점 분석 트리거 - NVD 기준 보안 취약점 매핑 (Service C 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{settings.service_c_url}/api/v1/analyze",
                json={"project_id": project_id},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"취약점 분석 서비스에 연결할 수 없습니다. (Service C 실행 확인)")


@router.get("/{project_id}/snapshots")
async def get_project_snapshots(
    project_id: int,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
):
    """프로젝트 스냅샷(분석 이력) 조회 - 최신 상태 포함 (Service A 프록시)"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{settings.service_a_url}/api/v1/projects/{project_id}/snapshots",
                params={"limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.get("/{project_id}/libraries")
async def get_project_libraries(
    project_id: int,
    snapshot_id: int = None,
    ecosystem: str = None,
    is_direct: bool = None,
    skip: int = 0,
    limit: int = 500,
    current_user: User = Depends(get_current_user),
):
    """프로젝트 라이브러리 목록 조회 (Service A 프록시)"""
    try:
        params = {"skip": skip, "limit": limit}
        if snapshot_id:
            params["snapshot_id"] = snapshot_id
        if ecosystem:
            params["ecosystem"] = ecosystem
        if is_direct is not None:
            params["is_direct"] = is_direct
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{settings.service_a_url}/api/v1/projects/{project_id}/libraries",
                params=params,
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.get("/{project_id}/libraries/tree")
async def get_project_library_tree(
    project_id: int,
    snapshot_id: int = None,
    current_user: User = Depends(get_current_user),
):
    """프로젝트 라이브러리 Hierarchy 트리 조회 (Service A 프록시)"""
    try:
        params = {}
        if snapshot_id:
            params["snapshot_id"] = snapshot_id
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.get(
                f"{settings.service_a_url}/api/v1/projects/{project_id}/libraries/tree",
                params=params,
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")


@router.get("/{project_id}/libraries/{lib_id}/dependents")
async def get_library_dependents(
    project_id: int,
    lib_id: int,
    snapshot_id: int = None,
    current_user: User = Depends(get_current_user),
):
    """역추적 API: 특정 라이브러리를 참조하는 부모 의존성 체인 조회 (Service A 프록시)"""
    try:
        params = {}
        if snapshot_id:
            params["snapshot_id"] = snapshot_id
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{settings.service_a_url}/api/v1/projects/{project_id}/libraries/{lib_id}/dependents",
                params=params,
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=503, detail="프로젝트 서비스에 연결할 수 없습니다.")
