"""
Service C - 취약점 매핑 서비스
라이브러리-CVE 매핑을 통해 취약점 도출
"""
from datetime import datetime
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import text
import httpx
from packaging.version import Version, InvalidVersion

from app.config import settings
from common.models import (
    Project, ProjectSnapshot, Library, ProjectLibrary,
    CVEEntry, CVECPEMatch, VulnerabilityResult, VulnerabilityStatus
)
from common.utils.logger import get_logger

logger = get_logger("vnd-analyzer.service")

# CPE 생태계 매핑 (ecosystem -> CPE part 패턴)
ECOSYSTEM_CPE_MAP = {
    "pypi": ["python", "pypi"],
    "npm": ["node.js", "nodejs", "npm"],
    "maven": ["java", "maven"],
    "go": ["go", "golang"],
    "gem": ["ruby", "rubygems"],
    "nuget": ["dotnet", ".net", "csharp"],
}


class AnalyzerService:
    """취약점 도출 서비스"""

    def __init__(self, db: Session):
        self.db = db

    async def analyze_project(self, project_id: int, snapshot_id: Optional[int] = None) -> dict:
        """프로젝트 취약점 분석"""
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return {"error": "프로젝트를 찾을 수 없습니다."}

        # 최신 스냅샷 조회
        if not snapshot_id:
            snapshot = (
                self.db.query(ProjectSnapshot)
                .filter(ProjectSnapshot.project_id == project_id, ProjectSnapshot.status == "done")
                .order_by(ProjectSnapshot.created_at.desc())
                .first()
            )
        else:
            snapshot = self.db.query(ProjectSnapshot).filter(ProjectSnapshot.id == snapshot_id).first()

        if not snapshot:
            return {"error": "분석할 스냅샷이 없습니다."}

        # 스냅샷의 라이브러리 목록 조회
        proj_libs = (
            self.db.query(ProjectLibrary, Library)
            .join(Library, ProjectLibrary.library_id == Library.id)
            .filter(ProjectLibrary.snapshot_id == snapshot.id)
            .all()
        )

        logger.info(f"프로젝트 {project_id} 취약점 분석 시작: {len(proj_libs)}개 라이브러리")

        new_vulns = 0
        for proj_lib, library in proj_libs:
            vulns = await self._match_library_to_cves(library)
            for cve_id in vulns:
                # 이미 존재하는 취약점 확인
                existing = self.db.query(VulnerabilityResult).filter(
                    VulnerabilityResult.project_id == project_id,
                    VulnerabilityResult.library_id == library.id,
                    VulnerabilityResult.cve_id == cve_id,
                ).first()

                if not existing:
                    vuln = VulnerabilityResult(
                        project_id=project_id,
                        snapshot_id=snapshot.id,
                        library_id=library.id,
                        cve_id=cve_id,
                        status=VulnerabilityStatus.DETECTED,
                        analyzed_at=datetime.utcnow(),
                    )
                    self.db.add(vuln)
                    new_vulns += 1

        self.db.commit()
        logger.info(f"프로젝트 {project_id} 분석 완료: {new_vulns}개 신규 취약점 발견")

        # LLM 조치법 생성 요청 (백그라운드)
        if new_vulns > 0:
            await self._request_llm_advice(project_id)

        return {"project_id": project_id, "new_vulnerabilities": new_vulns}

    async def analyze_all_projects(self) -> dict:
        """모든 활성 프로젝트 재분석 (NVD 업데이트 후 트리거)"""
        projects = self.db.query(Project).filter(Project.is_active == True).all()
        total_new = 0
        for project in projects:
            try:
                result = await self.analyze_project(project.id)
                total_new += result.get("new_vulnerabilities", 0)
            except Exception as e:
                logger.error(f"프로젝트 {project.id} 분석 실패: {e}")
        return {"analyzed_projects": len(projects), "total_new_vulnerabilities": total_new}

    async def _match_library_to_cves(self, library: Library) -> List[str]:
        """라이브러리와 매핑되는 CVE ID 목록 반환"""
        matched_cves = []

        # 1. CPE URI 직접 매핑 (라이브러리에 CPE가 있는 경우)
        if library.cpe_uri:
            cpe_matches = (
                self.db.query(CVECPEMatch)
                .filter(CVECPEMatch.cpe_uri.ilike(f"%{library.name}%"))
                .all()
            )
            for match in cpe_matches:
                if self._is_version_affected(library.version, match):
                    matched_cves.append(match.cve_id)

        # 2. 라이브러리명 기반 CPE 검색
        else:
            # 생태계에 맞는 CPE 패턴으로 검색
            ecosystem_keywords = ECOSYSTEM_CPE_MAP.get(library.ecosystem, [])
            name_parts = library.name.lower().replace("-", "_").replace(".", "_")

            cpe_matches = (
                self.db.query(CVECPEMatch)
                .filter(CVECPEMatch.cpe_uri.ilike(f"%{name_parts}%"))
                .all()
            )

            for match in cpe_matches:
                # 생태계 필터링
                cpe_lower = match.cpe_uri.lower()
                ecosystem_match = any(kw in cpe_lower for kw in ecosystem_keywords) if ecosystem_keywords else True
                if ecosystem_match and self._is_version_affected(library.version, match):
                    if match.cve_id not in matched_cves:
                        matched_cves.append(match.cve_id)

        return matched_cves

    def _is_version_affected(self, version_str: str, cpe_match: CVECPEMatch) -> bool:
        """라이브러리 버전이 CVE의 영향 범위에 포함되는지 확인"""
        try:
            lib_ver = Version(version_str)
        except InvalidVersion:
            # 버전 파싱 불가 시 보수적으로 취약하다고 판단
            return True

        try:
            # 정확한 버전 매핑 (버전 범위 없는 경우)
            if not any([
                cpe_match.version_start_including,
                cpe_match.version_start_excluding,
                cpe_match.version_end_including,
                cpe_match.version_end_excluding,
            ]):
                return True  # 범위 없으면 모든 버전 취약

            # 시작 버전 확인
            if cpe_match.version_start_including:
                if lib_ver < Version(cpe_match.version_start_including):
                    return False
            if cpe_match.version_start_excluding:
                if lib_ver <= Version(cpe_match.version_start_excluding):
                    return False

            # 종료 버전 확인
            if cpe_match.version_end_including:
                if lib_ver > Version(cpe_match.version_end_including):
                    return False
            if cpe_match.version_end_excluding:
                if lib_ver >= Version(cpe_match.version_end_excluding):
                    return False

            return True

        except InvalidVersion:
            return True

    async def _request_llm_advice(self, project_id: int):
        """Service D에 LLM 조치법 생성 요청"""
        try:
            # 조치법 없는 취약점 조회
            vulns_without_advice = (
                self.db.query(VulnerabilityResult)
                .filter(
                    VulnerabilityResult.project_id == project_id,
                    ~VulnerabilityResult.llm_advice.has(),
                )
                .limit(10)  # 한 번에 최대 10개
                .all()
            )

            for vuln in vulns_without_advice:
                try:
                    async with httpx.AsyncClient(timeout=60) as client:
                        await client.post(
                            f"{settings.service_d_url}/api/v1/advice/generate",
                            json={
                                "vulnerability_id": vuln.id,
                                "cve_id": vuln.cve_id,
                                "library_name": vuln.library.name if vuln.library else "",
                                "library_version": vuln.library.version if vuln.library else "",
                            },
                        )
                except Exception as e:
                    logger.warning(f"LLM 조치법 요청 실패 (vuln_id={vuln.id}): {e}")
        except Exception as e:
            logger.warning(f"LLM 조치법 요청 실패: {e}")
