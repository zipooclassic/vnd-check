"""
Service B - NVD 동기화 서비스
전체/증분 동기화 오케스트레이션

[전체 동기화 전략]
- 최신 연도부터 과거 방향으로 연도 단위 배치 수집
- 각 연도 배치 완료 시마다 DB 커밋 → 중단 재시작 시 최신 데이터부터 누적
- NVDSyncHistory.last_sync_year 컬럼으로 재개 지점 기록

[증분 동기화 전략]
- 마지막 성공 동기화 완료 시각 이후 변경분(lastModified 기준) 수집
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
import httpx

from app.config import settings
from app.services.nvd_client import NVDClient
from common.models import CVEEntry, CVECPEMatch, NVDSyncHistory, NVDSyncStatus, CVESeverity, APIKey, APIKeyType
from common.utils.logger import get_logger
from common.utils.crypto import decrypt_value

logger = get_logger("vnd-nvd-sync.service")

SEVERITY_MAP = {
    "CRITICAL": CVESeverity.CRITICAL,
    "HIGH": CVESeverity.HIGH,
    "MEDIUM": CVESeverity.MEDIUM,
    "LOW": CVESeverity.LOW,
    "NONE": CVESeverity.NONE,
}

# NVD CVE 데이터베이스 시작 연도 (1999년부터 존재)
NVD_FIRST_YEAR = 1999


class NVDSyncService:
    """NVD 동기화 서비스"""

    def __init__(self, db: Session):
        self.db = db
        api_key = self._resolve_nvd_api_key()
        self.client = NVDClient(api_key=api_key)

    def _resolve_nvd_api_key(self) -> str | None:
        """
        NVD API Key 해소:
        1. DB api_keys 테이블에서 NVD 타입 활성 키 조회 (가장 최근 등록 키 사용)
        2. DB 키가 없으면 .env의 nvd_api_key로 폴백
        """
        db_key = (
            self.db.query(APIKey)
            .filter(APIKey.key_type == APIKeyType.NVD, APIKey.is_active == True)
            .order_by(APIKey.created_at.desc())
            .first()
        )
        if db_key:
            try:
                plain = decrypt_value(db_key.encrypted_value)
                if plain:
                    logger.info(f"NVD API Key: DB 등록 키 사용 (id={db_key.id}, name={db_key.name!r})")
                    return plain
            except Exception as e:
                logger.warning(f"DB NVD key 복호화 실패, .env 키로 폴백: {e}")

        # .env 폴백
        env_key = settings.nvd_api_key or None
        if env_key:
            logger.info("NVD API Key: .env 파일 키 사용")
        else:
            logger.info("NVD API Key 없음 — 요청 제한 적용 (6초 간격)")
        return env_key

    # ------------------------------------------------------------------
    # 전체 동기화 — 최신 연도부터 역순으로 연도별 배치 수집
    # ------------------------------------------------------------------

    async def run_full_sync(self, resume: bool = True) -> NVDSyncHistory:
        """
        전체 동기화 (최초 1회 또는 수동 트리거)

        Args:
            resume: True이면 이전 중단 지점(last_sync_year)부터 재개.
                    False이면 현재 연도부터 처음 시작.

        전략:
        - 항상 새 NVDSyncHistory row 생성 (이력 무결성 보존)
        - 재개 시작 연도만 이전 FAILED/RUNNING 이력의 last_sync_year에서 읽음
        - 이전 이력 row는 상태 변경 없이 그대로 보존
        """
        current_year = datetime.utcnow().year

        # ① 재개 시작 연도 결정 (이전 이력에서 "읽기만" 함)
        resume_year = current_year  # 기본: 현재 연도부터
        if resume:
            prev = (
                self.db.query(NVDSyncHistory)
                .filter(NVDSyncHistory.sync_type == "full")
                .filter(NVDSyncHistory.status.in_([NVDSyncStatus.RUNNING, NVDSyncStatus.FAILED]))
                .order_by(NVDSyncHistory.started_at.desc())
                .first()
            )
            if prev and prev.last_sync_year is not None:
                # 마지막으로 완료된 연도의 이전 연도부터 재개
                resume_year = prev.last_sync_year - 1
                logger.info(
                    f"이전 동기화 재개 지점 감지 (이력 id={prev.id}, "
                    f"last_sync_year={prev.last_sync_year}) "
                    f"→ {resume_year}년부터 재개"
                )

        # ② 항상 새 이력 row 생성 (기존 이력 row는 절대 수정하지 않음)
        history = NVDSyncHistory(
            sync_type="full",
            status=NVDSyncStatus.RUNNING,
            started_at=datetime.utcnow(),
            last_sync_year=resume_year,
        )
        self.db.add(history)
        self.db.commit()
        self.db.refresh(history)

        logger.info(f"NVD 전체 동기화 시작 (최신순: {resume_year}년 → {NVD_FIRST_YEAR}년)")

        total_inserted = 0
        total_updated = 0
        total_fetched = 0

        try:
            now = datetime.utcnow()
            # NVD API 최대 허용 범위: 120일 → 여유 있게 90일(3개월) 단위로 분할
            CHUNK_DAYS = 90

            for year in range(resume_year, NVD_FIRST_YEAR - 1, -1):
                year_start = datetime(year, 1, 1, 0, 0, 0)
                # 현재 연도는 미래 날짜를 포함하면 NVD API 404 → now로 제한
                year_cap = min(datetime(year, 12, 31, 23, 59, 59), now)

                year_fetched_total = 0
                logger.info(f"연도 배치 시작: {year}년 ({year_start.date()} ~ {year_cap.date()})")

                # 연도 내 90일 청크 분할 (정순: year_start → year_cap)
                cursor = year_start
                while cursor <= year_cap:
                    chunk_start = cursor
                    chunk_end = min(cursor + timedelta(days=CHUNK_DAYS - 1, hours=23, minutes=59, seconds=59), year_cap)

                    chunk_inserted, chunk_updated, chunk_fetched = await self._sync_date_range(
                        pub_start_date=chunk_start,
                        pub_end_date=chunk_end,
                    )
                    total_fetched += chunk_fetched
                    total_inserted += chunk_inserted
                    total_updated += chunk_updated
                    year_fetched_total += chunk_fetched

                    if chunk_fetched > 0:
                        logger.info(
                            f"  청크 완료: {chunk_start.date()} ~ {chunk_end.date()} "
                            f"({chunk_fetched}개, 신규:{chunk_inserted}, 업데이트:{chunk_updated})"
                        )

                    cursor = chunk_end + timedelta(seconds=1)

                # 연도 완료 → 재개 지점 저장
                history.last_sync_year = year
                history.total_fetched = total_fetched
                history.total_inserted = total_inserted
                history.total_updated = total_updated
                self.db.commit()

                logger.info(
                    f"{year}년 배치 완료: {year_fetched_total}개 "
                    f"누적: {total_fetched:,}개"
                )

            history.status = NVDSyncStatus.SUCCESS
            history.completed_at = datetime.utcnow()
            self.db.commit()

            logger.info(f"전체 동기화 완료: 총 {total_fetched:,}개 (신규:{total_inserted}, 업데이트:{total_updated})")

            # Service C에 재분석 트리거
            await self._notify_analyzer()
            return history

        except Exception as e:
            logger.error(f"전체 동기화 실패: {e}", exc_info=True)
            history.status = NVDSyncStatus.FAILED
            history.error_message = str(e)[:500]
            history.completed_at = datetime.utcnow()
            self.db.commit()
            raise

    # ------------------------------------------------------------------
    # 증분 동기화 — 마지막 성공 시각 이후 변경분
    # ------------------------------------------------------------------

    async def run_incremental_sync(self) -> NVDSyncHistory:
        """
        증분 동기화 (마지막 성공 동기화 이후 변경된 CVE 수집)

        - lastModified 기준으로 변경분만 수집
        - 이전 성공 이력이 없으면 최근 7일 수집 (전체 동기화 미완료 대비)
        - NVD API는 최대 120일 범위 허용 → 초과 시 30일 단위로 분할
        """
        # 마지막 성공한 동기화 시간 조회
        last_sync = (
            self.db.query(NVDSyncHistory)
            .filter(NVDSyncHistory.status == NVDSyncStatus.SUCCESS)
            .order_by(NVDSyncHistory.completed_at.desc())
            .first()
        )

        now = datetime.utcnow()
        if not last_sync:
            # 이전 성공 이력 없음 → 최근 7일만 수집
            sync_from = now - timedelta(days=7)
            logger.info("이전 성공 이력 없음 — 최근 7일 증분 수집 시작")
        else:
            sync_from = last_sync.completed_at - timedelta(hours=1)  # 1시간 여유
            logger.info(f"증분 동기화 시작: {sync_from} ~ {now}")

        history = NVDSyncHistory(
            sync_type="incremental",
            status=NVDSyncStatus.RUNNING,
            started_at=now,
            sync_from_date=sync_from,
            sync_to_date=now,
        )
        self.db.add(history)
        self.db.commit()
        self.db.refresh(history)

        try:
            total_inserted, total_updated, total_fetched = 0, 0, 0

            # NVD API 최대 허용 범위 120일 → 30일 단위로 분할 수집
            chunk_days = 30
            cursor = sync_from
            while cursor < now:
                chunk_end = min(cursor + timedelta(days=chunk_days), now)
                inserted, updated, fetched = await self._sync_date_range(
                    last_mod_start_date=cursor,
                    last_mod_end_date=chunk_end,
                )
                total_inserted += inserted
                total_updated += updated
                total_fetched += fetched

                if fetched > 0:
                    logger.info(
                        f"증분 구간 완료: {cursor.date()} ~ {chunk_end.date()} "
                        f"({fetched}개, 신규:{inserted}, 업데이트:{updated})"
                    )

                cursor = chunk_end + timedelta(seconds=1)

            self.db.commit()
            history.status = NVDSyncStatus.SUCCESS
            history.completed_at = datetime.utcnow()
            history.total_fetched = total_fetched
            history.total_inserted = total_inserted
            history.total_updated = total_updated
            self.db.commit()

            logger.info(f"증분 동기화 완료: {total_fetched}개 (신규:{total_inserted}, 업데이트:{total_updated})")

            if total_fetched > 0:
                await self._notify_analyzer()

            return history

        except Exception as e:
            logger.error(f"증분 동기화 실패: {e}", exc_info=True)
            history.status = NVDSyncStatus.FAILED
            history.error_message = str(e)[:500]
            history.completed_at = datetime.utcnow()
            self.db.commit()
            raise

    # ------------------------------------------------------------------
    # 내부 헬퍼
    # ------------------------------------------------------------------

    async def _sync_date_range(
        self,
        pub_start_date=None,
        pub_end_date=None,
        last_mod_start_date=None,
        last_mod_end_date=None,
    ) -> tuple:
        """
        지정 날짜 범위의 CVE를 페이징으로 수집하여 upsert.

        Returns:
            (inserted, updated, total_fetched)
        """
        inserted, updated, fetched = 0, 0, 0

        async for vuln_data in self.client.fetch_all_cves(
            pub_start_date=pub_start_date,
            pub_end_date=pub_end_date,
            last_mod_start_date=last_mod_start_date,
            last_mod_end_date=last_mod_end_date,
        ):
            parsed = self.client.parse_cve_entry(vuln_data)
            result = await self._upsert_cve(parsed)
            fetched += 1
            if result == "inserted":
                inserted += 1
            else:
                updated += 1

            # 500건마다 중간 flush (메모리 절약)
            if fetched % 500 == 0:
                self.db.flush()

        # 범위 내 처리 완료 후 커밋
        if fetched > 0:
            self.db.commit()

        return inserted, updated, fetched

    async def _upsert_cve(self, parsed: dict) -> str:
        """CVE 데이터 upsert (신규/업데이트)"""
        cve_id = parsed["cve_id"]
        cpe_matches = parsed.pop("cpe_matches", [])

        existing = self.db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id).first()

        severity_str = parsed.get("severity")
        severity = SEVERITY_MAP.get(severity_str.upper() if severity_str else "", None)
        parsed["severity"] = severity

        if existing:
            for key, value in parsed.items():
                setattr(existing, key, value)
            # CPE 매핑 재생성
            self.db.query(CVECPEMatch).filter(CVECPEMatch.cve_id == cve_id).delete()
            result = "updated"
        else:
            existing = CVEEntry(**parsed)
            self.db.add(existing)
            self.db.flush()
            result = "inserted"

        # CPE 매핑 저장
        for cpe in cpe_matches:
            self.db.add(CVECPEMatch(cve_id=cve_id, **cpe))

        return result

    async def _notify_analyzer(self):
        """Service C에 재분석 트리거"""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(f"{settings.service_c_url}/api/v1/analyze/all")
        except Exception as e:
            logger.warning(f"Service C 알림 실패 (무시): {e}")
