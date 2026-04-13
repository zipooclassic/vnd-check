"""
Service A - 폴링 스케줄러
주기적으로 등록된 프로젝트를 폴링하여 변경 감지 및 분석 트리거
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from common.utils.logger import get_logger
from app.config import settings

logger = get_logger("vnd-collector.scheduler")
_scheduler = AsyncIOScheduler()


async def _poll_all_projects():
    """등록된 모든 활성 프로젝트 폴링"""
    from app.database import SessionLocal
    from app.services.collector_service import CollectorService
    from common.models import Project

    db = SessionLocal()
    try:
        projects = db.query(Project).filter(Project.is_active == True, Project.auto_analyze == True).all()
        logger.info(f"폴링 시작: {len(projects)}개 프로젝트")
        service = CollectorService(db)
        for project in projects:
            try:
                await service.analyze_project(project.id)
            except Exception as e:
                logger.error(f"프로젝트 {project.id} 폴링 실패: {e}")
    finally:
        db.close()


def start_scheduler():
    """스케줄러 시작"""
    interval_minutes = settings.collector_poll_interval_minutes
    _scheduler.add_job(
        _poll_all_projects,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="poll_projects",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(f"폴링 스케줄러 시작 (간격: {interval_minutes}분)")


def stop_scheduler():
    """스케줄러 종료"""
    if _scheduler.running:
        _scheduler.shutdown()
        logger.info("폴링 스케줄러 종료")
