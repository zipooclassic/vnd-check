"""
Service A - Webhook 수신 API
GitHub/GitLab push 이벤트를 수신하여 자동 분석 트리거
"""
import hmac
import hashlib
import json
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Header
from sqlalchemy.orm import Session
from fastapi import Depends
from typing import Optional

from app.database import get_db
from common.models import Project, RepositoryType
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.api.webhooks")
router = APIRouter()


def _verify_github_signature(payload: bytes, secret: str, signature: str) -> bool:
    """GitHub Webhook 서명 검증 (HMAC-SHA256)"""
    expected = "sha256=" + hmac.new(
        secret.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def _verify_gitlab_token(secret: str, token: str) -> bool:
    """GitLab Webhook 토큰 검증"""
    return hmac.compare_digest(secret, token)


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: Optional[str] = Header(None),
    x_hub_signature_256: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """GitHub Webhook 수신"""
    payload = await request.body()
    payload_json = json.loads(payload)

    # 저장소 정보 추출
    repo_info = payload_json.get("repository", {})
    repo_owner = repo_info.get("owner", {}).get("login", "")
    repo_name = repo_info.get("name", "")

    # DB에서 프로젝트 조회
    project = db.query(Project).filter(
        Project.repo_owner == repo_owner,
        Project.repo_name == repo_name,
        Project.repo_type == RepositoryType.GITHUB,
        Project.is_active == True,
    ).first()

    if not project:
        logger.info(f"등록되지 않은 GitHub 저장소 Webhook: {repo_owner}/{repo_name}")
        return {"status": "ignored", "reason": "unregistered repository"}

    # 서명 검증
    if project.webhook_secret and x_hub_signature_256:
        if not _verify_github_signature(payload, project.webhook_secret, x_hub_signature_256):
            raise HTTPException(status_code=401, detail="Webhook 서명 검증 실패")

    # push 이벤트만 처리
    if x_github_event not in ("push", "create"):
        return {"status": "ignored", "event": x_github_event}

    # 브랜치 확인
    ref = payload_json.get("ref", "")
    pushed_branch = ref.replace("refs/heads/", "")
    if pushed_branch != project.branch:
        return {"status": "ignored", "reason": f"branch mismatch: {pushed_branch} != {project.branch}"}

    commit_hash = payload_json.get("after", "")
    commit_message = payload_json.get("head_commit", {}).get("message", "")
    commit_author = payload_json.get("head_commit", {}).get("author", {}).get("name", "")

    logger.info(f"GitHub push 이벤트 수신: {repo_owner}/{repo_name}@{commit_hash[:8]}")

    background_tasks.add_task(
        _process_webhook_event,
        project.id, commit_hash, commit_message, commit_author
    )

    return {"status": "accepted", "project_id": project.id, "commit": commit_hash[:8]}


@router.post("/gitlab")
async def gitlab_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_gitlab_event: Optional[str] = Header(None),
    x_gitlab_token: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """GitLab Webhook 수신"""
    payload_json = await request.json()

    project_info = payload_json.get("project", {})
    repo_owner = project_info.get("namespace", "")
    repo_name = project_info.get("name", "")

    project = db.query(Project).filter(
        Project.repo_owner == repo_owner,
        Project.repo_name == repo_name,
        Project.repo_type == RepositoryType.GITLAB,
        Project.is_active == True,
    ).first()

    if not project:
        return {"status": "ignored", "reason": "unregistered repository"}

    if project.webhook_secret and x_gitlab_token:
        if not _verify_gitlab_token(project.webhook_secret, x_gitlab_token):
            raise HTTPException(status_code=401, detail="Webhook 토큰 검증 실패")

    if x_gitlab_event not in ("Push Hook", "Tag Push Hook"):
        return {"status": "ignored", "event": x_gitlab_event}

    ref = payload_json.get("ref", "")
    pushed_branch = ref.replace("refs/heads/", "")
    if pushed_branch != project.branch:
        return {"status": "ignored", "reason": f"branch mismatch"}

    commits = payload_json.get("commits", [])
    commit_hash = payload_json.get("checkout_sha", "")
    commit_message = commits[0].get("message", "") if commits else ""
    commit_author = commits[0].get("author", {}).get("name", "") if commits else ""

    logger.info(f"GitLab push 이벤트 수신: {repo_owner}/{repo_name}@{commit_hash[:8]}")

    background_tasks.add_task(
        _process_webhook_event,
        project.id, commit_hash, commit_message, commit_author
    )

    return {"status": "accepted", "project_id": project.id}


async def _process_webhook_event(
    project_id: int,
    commit_hash: str,
    commit_message: str,
    commit_author: str,
):
    """Webhook 이벤트 처리 (백그라운드)"""
    from app.services.collector_service import CollectorService
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        service = CollectorService(db)
        await service.analyze_project(
            project_id,
            commit_hash=commit_hash,
            commit_message=commit_message,
            commit_author=commit_author,
        )
    except Exception as e:
        logger.error(f"Webhook 이벤트 처리 실패 (project_id={project_id}): {e}")
    finally:
        db.close()
