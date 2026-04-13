"""
Service A - GitHub API 연동 서비스
"""
import httpx
from typing import Optional, List, Dict, Any
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.github")

GITHUB_API_BASE = "https://api.github.com"

# node_modules 같은 불필요한 경로 제외
EXCLUDE_PATH_PREFIXES = (
    "node_modules/", ".git/", "vendor/", "dist/", "build/",
    ".terraform/", "__pycache__/",
)


class GitHubService:
    """GitHub REST API v3 클라이언트"""

    def __init__(self, token: str):
        self.token = token
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        } if token else {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        # 인증 실패 시 fallback 헤더 (공개 저장소용)
        self._no_auth_headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _fallback_headers(self, resp_status: int):
        """401/403 시 fallback 헤더 반환, 그 외 None"""
        if resp_status in (401, 403) and self.token:
            return self._no_auth_headers
        return None

    async def get_repo_info(self, owner: str, repo: str) -> Dict[str, Any]:
        """저장소 기본 정보 조회"""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
                headers=self.headers,
            )
            headers = self._fallback_headers(resp.status_code)
            if headers:
                logger.warning(f"get_repo_info: 인증 실패({resp.status_code}), 토큰 없이 재시도")
                resp = await client.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}", headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def get_file_content(self, owner: str, repo: str, path: str, ref: str = "main") -> Optional[str]:
        """파일 내용 조회 (base64 디코딩) - 401 시 토큰 없이 재시도"""
        import base64
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=self.headers, params={"ref": ref})
            fallback = self._fallback_headers(resp.status_code)
            if fallback:
                logger.warning(f"get_file_content({path}): 인증 실패({resp.status_code}), 재시도")
                resp = await client.get(url, headers=fallback, params={"ref": ref})
            if resp.status_code == 404:
                return None
            if resp.status_code != 200:
                logger.warning(f"get_file_content({path}): HTTP {resp.status_code}")
                return None
            data = resp.json()
            if data.get("encoding") == "base64":
                return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
            return data.get("content", "")

    async def get_tree(self, owner: str, repo: str, ref: str = "main") -> List[Dict[str, Any]]:
        """저장소 파일 트리 조회 (재귀) - 401 시 토큰 없이 재시도, 네트워크 오류 재시도"""
        import asyncio
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{ref}"
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=60) as client:
                    resp = await client.get(url, headers=self.headers, params={"recursive": "1"})
                    fallback = self._fallback_headers(resp.status_code)
                    if fallback:
                        logger.warning(f"get_tree({owner}/{repo}@{ref}): 인증 실패({resp.status_code}), 토큰 없이 재시도")
                        resp = await client.get(url, headers=fallback, params={"recursive": "1"})
                    resp.raise_for_status()
                    data = resp.json()
                    tree = data.get("tree", [])
                    logger.info(f"get_tree: {owner}/{repo}@{ref} → {len(tree)}개 항목")
                    if data.get("truncated"):
                        logger.warning(f"get_tree: 결과가 잘림 (truncated=true) - 대형 저장소")
                    return tree
            except (httpx.ConnectError, httpx.TimeoutException) as e:
                if attempt == 0:
                    logger.warning(f"get_tree 네트워크 오류, 2초 후 재시도: {e}")
                    await asyncio.sleep(2)
                else:
                    raise

    async def get_default_branch(self, owner: str, repo: str) -> str:
        """저장소의 기본 브랜치(default_branch) 조회"""
        try:
            info = await self.get_repo_info(owner, repo)
            return info.get("default_branch", "main")
        except Exception:
            return "main"

    async def get_latest_commit(self, owner: str, repo: str, branch: str) -> Optional[Dict[str, Any]]:
        """브랜치 최신 커밋 조회
        - 401/403: 토큰 없이 재시도
        - 422(브랜치 없음): 저장소 기본 브랜치로 자동 폴백
        - 네트워크 오류: 1회 재시도
        """
        import asyncio

        async def _fetch(b: str, headers: dict) -> Optional[httpx.Response]:
            url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/commits/{b}"
            for attempt in range(2):
                try:
                    async with httpx.AsyncClient(timeout=30) as client:
                        return await client.get(url, headers=headers)
                except (httpx.ConnectError, httpx.TimeoutException) as e:
                    if attempt == 0:
                        logger.warning(f"get_latest_commit 네트워크 오류, 재시도: {e}")
                        await asyncio.sleep(2)
                    else:
                        raise
            return None

        # 1차 시도: 지정 브랜치 + 현재 헤더
        resp = await _fetch(branch, self.headers)
        if resp is None:
            return None

        # 401/403: 토큰 없이 재시도
        fallback = self._fallback_headers(resp.status_code)
        if fallback:
            logger.warning(f"get_latest_commit: 인증 실패({resp.status_code}), 재시도: {owner}/{repo}")
            resp = await _fetch(branch, fallback)
            if resp is None:
                return None

        # 422: 브랜치가 존재하지 않음 → 기본 브랜치로 폴백
        if resp.status_code == 422:
            default_branch = await self.get_default_branch(owner, repo)
            if default_branch != branch:
                logger.warning(
                    f"get_latest_commit: 브랜치 '{branch}' 없음(422), "
                    f"기본 브랜치 '{default_branch}'로 폴백: {owner}/{repo}"
                )
                resp = await _fetch(default_branch, self.headers)
                if resp is None:
                    return None
                fallback = self._fallback_headers(resp.status_code)
                if fallback:
                    resp = await _fetch(default_branch, fallback)
                # 응답에 실제 사용 브랜치 정보 추가
                if resp and resp.status_code == 200:
                    data = resp.json()
                    data["_actual_branch"] = default_branch
                    return data

        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    async def find_dependency_files(self, owner: str, repo: str, ref: str) -> List[str]:
        """저장소에서 의존성 파일 경로 목록 반환 - 401 fallback 포함"""
        DEPENDENCY_FILES = {
            "requirements.txt", "pyproject.toml", "Pipfile", "setup.py", "setup.cfg",
            "package.json", "package-lock.json", "yarn.lock",
            "pom.xml", "build.gradle", "build.gradle.kts",
            "go.mod",
            "Gemfile", "Gemfile.lock",
            # .NET Central Package Management
            "Directory.Packages.props", "Packages.props",
        }
        DEPENDENCY_EXTENSIONS = {".csproj", ".fsproj"}

        try:
            tree = await self.get_tree(owner, repo, ref)
            found = []
            for item in tree:
                if item.get("type") != "blob":
                    continue
                path = item.get("path", "")

                # 불필요한 경로 제외
                lower_path = path.lower()
                if any(lower_path.startswith(prefix) for prefix in EXCLUDE_PATH_PREFIXES):
                    continue

                filename = path.split("/")[-1]
                ext = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""

                if filename in DEPENDENCY_FILES or ext in DEPENDENCY_EXTENSIONS:
                    found.append(path)

            logger.info(f"find_dependency_files: {owner}/{repo} → {len(found)}개 발견: {found}")
            return found
        except Exception as e:
            logger.error(f"파일 트리 조회 실패 ({owner}/{repo}): {e}", exc_info=True)
            return []
