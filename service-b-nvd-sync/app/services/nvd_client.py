"""
Service B - NVD REST API v2.0 클라이언트
https://nvd.nist.gov/developers/vulnerabilities
"""
import asyncio
import httpx
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from common.utils.logger import get_logger

logger = get_logger("vnd-nvd-sync.nvd_client")

NVD_API_BASE = "https://services.nvd.nist.gov/rest/json/cves/2.0"
RESULTS_PER_PAGE = 2000  # NVD API 최대값


class NVDClient:
    """NVD REST API v2.0 클라이언트"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key
        self.headers = {}
        if api_key:
            self.headers["apiKey"] = api_key
        # API Key 없으면 6초 대기, 있으면 0.6초
        self.rate_limit_delay = 0.6 if api_key else 6.0

    async def fetch_cves(
        self,
        start_index: int = 0,
        pub_start_date: Optional[datetime] = None,
        pub_end_date: Optional[datetime] = None,
        last_mod_start_date: Optional[datetime] = None,
        last_mod_end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """CVE 목록 조회 (단일 페이지) — 404/429 시 exponential backoff 재시도"""
        params: Dict[str, Any] = {
            "startIndex": start_index,
            "resultsPerPage": RESULTS_PER_PAGE,
        }

        if pub_start_date:
            params["pubStartDate"] = pub_start_date.strftime("%Y-%m-%dT%H:%M:%S.000")
        if pub_end_date:
            params["pubEndDate"] = pub_end_date.strftime("%Y-%m-%dT%H:%M:%S.000")
        if last_mod_start_date:
            params["lastModStartDate"] = last_mod_start_date.strftime("%Y-%m-%dT%H:%M:%S.000")
        if last_mod_end_date:
            params["lastModEndDate"] = last_mod_end_date.strftime("%Y-%m-%dT%H:%M:%S.000")

        # 404/429 rate limit 대응: exponential backoff 재시도
        retry_delays = [10, 30, 90]  # 최대 3회: 10초 → 30초 → 90초
        last_error = None

        for attempt, delay in enumerate([0] + retry_delays, start=0):
            if delay > 0:
                logger.warning(
                    f"NVD API 오류 ({last_error}) — {delay}초 후 재시도 "
                    f"(시도 {attempt}/{len(retry_delays)}): startIndex={start_index}"
                )
                await asyncio.sleep(delay)

            try:
                async with httpx.AsyncClient(timeout=60) as client:
                    resp = await client.get(NVD_API_BASE, headers=self.headers, params=params)
                    if resp.status_code in (404, 429):
                        last_error = f"{resp.status_code}"
                        continue  # 재시도
                    resp.raise_for_status()
                    return resp.json()
            except httpx.HTTPStatusError as e:
                if e.response.status_code in (404, 429):
                    last_error = str(e.response.status_code)
                    continue  # 재시도
                raise
            except httpx.TimeoutException:
                last_error = "timeout"
                continue  # 재시도

        # 재시도 모두 실패
        raise httpx.HTTPStatusError(
            f"NVD API {last_error} — {len(retry_delays)}회 재시도 후 실패. params={params}",
            request=None,
            response=None,
        )

    async def fetch_all_cves(
        self,
        pub_start_date: Optional[datetime] = None,
        pub_end_date: Optional[datetime] = None,
        last_mod_start_date: Optional[datetime] = None,
        last_mod_end_date: Optional[datetime] = None,
    ):
        """전체 CVE 페이지네이션 수집 (제너레이터)"""
        start_index = 0
        total_results = None

        while True:
            logger.info(f"NVD API 요청: startIndex={start_index}")
            try:
                data = await self.fetch_cves(
                    start_index=start_index,
                    pub_start_date=pub_start_date,
                    pub_end_date=pub_end_date,
                    last_mod_start_date=last_mod_start_date,
                    last_mod_end_date=last_mod_end_date,
                )
            except httpx.HTTPStatusError as e:
                logger.error(f"NVD API 오류: {e.response.status_code} - {e.response.text[:200]}")
                raise

            if total_results is None:
                total_results = data.get("totalResults", 0)
                logger.info(f"총 CVE 수: {total_results:,}")

            vulnerabilities = data.get("vulnerabilities", [])
            if not vulnerabilities:
                break

            for vuln in vulnerabilities:
                yield vuln

            start_index += len(vulnerabilities)
            if start_index >= total_results:
                break

            # Rate Limit 준수
            await asyncio.sleep(self.rate_limit_delay)

    def parse_cve_entry(self, vuln_data: Dict[str, Any]) -> Dict[str, Any]:
        """NVD API 응답에서 CVE 정보 파싱"""
        cve = vuln_data.get("cve", {})
        cve_id = cve.get("id", "")

        # 설명 (영문 우선)
        descriptions = cve.get("descriptions", [])
        description = next(
            (d["value"] for d in descriptions if d.get("lang") == "en"),
            descriptions[0]["value"] if descriptions else ""
        )

        # CVSS 점수
        metrics = cve.get("metrics", {})
        cvss_v3_score, cvss_v3_vector, cvss_v4_score, cvss_v4_vector = None, None, None, None
        severity = None

        # CVSS v3.1 우선, 없으면 v3.0
        for key in ("cvssMetricV31", "cvssMetricV30"):
            if key in metrics and metrics[key]:
                m = metrics[key][0]
                cvss_data = m.get("cvssData", {})
                cvss_v3_score = cvss_data.get("baseScore")
                cvss_v3_vector = cvss_data.get("vectorString")
                severity = cvss_data.get("baseSeverity")
                break

        # CVSS v4.0
        if "cvssMetricV40" in metrics and metrics["cvssMetricV40"]:
            m = metrics["cvssMetricV40"][0]
            cvss_data = m.get("cvssData", {})
            cvss_v4_score = cvss_data.get("baseScore")
            cvss_v4_vector = cvss_data.get("vectorString")
            if not severity:
                severity = cvss_data.get("baseSeverity")

        # CWE
        weaknesses = cve.get("weaknesses", [])
        cwe_ids = []
        for w in weaknesses:
            for desc in w.get("description", []):
                if desc.get("value", "").startswith("CWE-"):
                    cwe_ids.append(desc["value"])

        # 참조 URL
        references = [r.get("url") for r in cve.get("references", []) if r.get("url")]

        # CPE 매핑
        cpe_matches = []
        for config in cve.get("configurations", []):
            for node in config.get("nodes", []):
                for cpe_match in node.get("cpeMatch", []):
                    if cpe_match.get("vulnerable", False):
                        cpe_matches.append({
                            "cpe_uri": cpe_match.get("criteria", ""),
                            "version_start_including": cpe_match.get("versionStartIncluding"),
                            "version_start_excluding": cpe_match.get("versionStartExcluding"),
                            "version_end_including": cpe_match.get("versionEndIncluding"),
                            "version_end_excluding": cpe_match.get("versionEndExcluding"),
                        })

        # 날짜 파싱
        def parse_dt(s):
            if not s:
                return None
            try:
                return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
            except Exception:
                return None

        return {
            "cve_id": cve_id,
            "description": description,
            "cvss_v3_score": cvss_v3_score,
            "cvss_v3_vector": cvss_v3_vector,
            "cvss_v4_score": cvss_v4_score,
            "cvss_v4_vector": cvss_v4_vector,
            "severity": severity,
            "cwe_ids": cwe_ids or None,
            "reference_urls": references or None,
            "published_date": parse_dt(cve.get("published")),
            "last_modified_date": parse_dt(cve.get("lastModified")),
            "nvd_status": cve.get("vulnStatus"),
            "cpe_matches": cpe_matches,
        }
