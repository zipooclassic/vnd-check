"""
Service B - NVD 동기화 스케줄러 (야간 증분 동기화)
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from common.utils.logger import get_logger
from app.config import settings

logger = get_logger("vnd-nvd-sync.scheduler")
_scheduler = AsyncIOScheduler()


async def _run_incremental_sync():
    """야간 증분 동기화 실행"""
    from app.database import SessionLocal
    from app.services.nvd_sync_service import NVDSyncService
    db = SessionLocal()
    try:
        service = NVDSyncService(db)
        await service.run_incremental_sync()
    except Exception as e:
        logger.error(f"야간 증분 동기화 실패: {e}")
    finally:
        db.close()


def start_scheduler():
    _scheduler.add_job(
        _run_incremental_sync,
        trigger=CronTrigger(hour=settings.nvd_sync_hour, minute=settings.nvd_sync_minute),
        id="nvd_incremental_sync",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(f"NVD 동기화 스케줄러 시작 (매일 {settings.nvd_sync_hour:02d}:{settings.nvd_sync_minute:02d})")


def stop_scheduler():
    if _scheduler.running:
        _scheduler.shutdown()
        logger.info("NVD 동기화 스케줄러 종료")
