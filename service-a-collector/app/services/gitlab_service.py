"""
Service A - GitLab API 연동 서비스
"""
import httpx
import base64
from typing import Optional, List, Dict, Any
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.gitlab")


class GitLabService:
    """GitLab REST API v4 클라이언트"""

    def __init__(self, token: str, gitlab_url: str = "https://gitlab.com"):
        self.token = token
        self.base_url = f"{gitlab_url.rstrip('/')}/api/v4"
        self.headers = {
            "PRIVATE-TOKEN": token,
            "Content-Type": "application/json",
        }

    def _encode_path(self, owner: str, repo: str) -> str:
        """프로젝트 경로를 URL 인코딩"""
        import urllib.parse
        return urllib.parse.quote(f"{owner}/{repo}", safe="")

    async def get_repo_info(self, owner: str, repo: str) -> Dict[str, Any]:
        """저장소 기본 정보 조회"""
        project_path = self._encode_path(owner, repo)
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.base_url}/projects/{project_path}",
                headers=self.headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_file_content(self, owner: str, repo: str, path: str, ref: str = "main") -> Optional[str]:
        """파일 내용 조회"""
        import urllib.parse
        project_path = self._encode_path(owner, repo)
        file_path = urllib.parse.quote(path, safe="")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.base_url}/projects/{project_path}/repository/files/{file_path}",
                headers=self.headers,
                params={"ref": ref},
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()
            content = data.get("content", "")
            encoding = data.get("encoding", "base64")
            if encoding == "base64":
                return base64.b64decode(content).decode("utf-8", errors="replace")
            return content

    async def get_tree(self, owner: str, repo: str, ref: str = "main") -> List[Dict[str, Any]]:
        """저장소 파일 트리 조회 (재귀, 페이지네이션)"""
        project_path = self._encode_path(owner, repo)
        all_items = []
        page = 1
        async with httpx.AsyncClient(timeout=60) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/projects/{project_path}/repository/tree",
                    headers=self.headers,
                    params={"ref": ref, "recursive": "true", "per_page": 100, "page": page},
                )
                resp.raise_for_status()
                items = resp.json()
                if not items:
                    break
                all_items.extend(items)
                if len(items) < 100:
                    break
                page += 1
        return all_items

    async def get_latest_commit(self, owner: str, repo: str, branch: str) -> Optional[Dict[str, Any]]:
        """브랜치 최신 커밋 조회"""
        project_path = self._encode_path(owner, repo)
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.base_url}/projects/{project_path}/repository/commits/{branch}",
                headers=self.headers,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()

    async def find_dependency_files(self, owner: str, repo: str, ref: str) -> List[str]:
        """저장소에서 의존성 파일 경로 목록 반환"""
        DEPENDENCY_FILES = {
            "requirements.txt", "pyproject.toml", "Pipfile", "setup.py",
            "package.json", "package-lock.json", "yarn.lock",
            "pom.xml", "build.gradle", "build.gradle.kts",
            "go.mod",
            "Gemfile", "Gemfile.lock",
        }
        DEPENDENCY_EXTENSIONS = {".csproj", ".fsproj"}

        try:
            tree = await self.get_tree(owner, repo, ref)
            found = []
            for item in tree:
                if item.get("type") != "blob":
                    continue
                path = item.get("path", "")
                filename = path.split("/")[-1]
                ext = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""
                if filename in DEPENDENCY_FILES or ext in DEPENDENCY_EXTENSIONS:
                    found.append(path)
            return found
        except Exception as e:
            logger.error(f"파일 트리 조회 실패 ({owner}/{repo}): {e}")
            return []
