"""
Service A - 수집 오케스트레이션 서비스
GitHub/GitLab에서 의존성 파일을 수집하고 DB에 저장 (전이 의존성 포함)
"""
from datetime import datetime
from typing import Optional, List, Dict
from sqlalchemy.orm import Session
import httpx

from app.config import settings
from app.services.github_service import GitHubService
from app.services.gitlab_service import GitLabService
from app.services.deps_dev_client import DepsDevClient, DepsDependency
from app.parsers.python_parser import PythonParser
from app.parsers.nodejs_parser import NodeJSParser
from app.parsers.java_parser import JavaParser
from app.parsers.go_ruby_parser import GoParser, RubyParser
from app.parsers.dotnet_parser import DotNetParser
from app.parsers.base_parser import ParsedLibrary
from common.models import (
    Project, ProjectSnapshot, Library, ProjectLibrary, LibraryDependency, RepositoryType
)
from common.utils.hash import generate_library_hash_key, generate_purl
from common.utils.logger import get_logger

logger = get_logger("vnd-collector.service")

PARSERS = [PythonParser(), NodeJSParser(), JavaParser(), GoParser(), RubyParser(), DotNetParser()]


class CollectorService:
    """라이브러리 수집 오케스트레이션 서비스"""

    def __init__(self, db: Session):
        self.db = db

    def _get_vcs_service(self, project: Project):
        """프로젝트 유형에 따라 VCS 서비스 반환 (api_key_id 우선 사용)"""
        token = None

        # 프로젝트에 api_key_id가 지정된 경우 DB에서 토큰 복호화
        if project.api_key_id:
            try:
                from common.models import APIKey
                from common.utils.crypto import decrypt_value
                api_key = self.db.query(APIKey).filter(
                    APIKey.id == project.api_key_id,
                    APIKey.is_active == True,
                ).first()
                if api_key:
                    token = decrypt_value(api_key.encrypted_value)
                    logger.info(f"프로젝트 {project.id}: API Key '{api_key.name}' 사용")
            except Exception as e:
                logger.warning(f"API Key 복호화 실패, 기본 토큰 사용: {e}")

        # 기본 토큰 fallback
        if project.repo_type == RepositoryType.GITHUB:
            return GitHubService(token=token or settings.github_token)
        else:
            return GitLabService(token=token or settings.gitlab_token, gitlab_url=settings.gitlab_url)

    async def analyze_project(
        self,
        project_id: int,
        commit_hash: Optional[str] = None,
        commit_message: Optional[str] = None,
        commit_author: Optional[str] = None,
    ) -> Optional[ProjectSnapshot]:
        """프로젝트 분석 실행"""
        project = self.db.query(Project).filter(Project.id == project_id).first()
        if not project:
            logger.error(f"프로젝트를 찾을 수 없음: {project_id}")
            return None

        # 스냅샷 생성
        snapshot = ProjectSnapshot(
            project_id=project_id,
            commit_hash=commit_hash or "unknown",
            commit_message=commit_message,
            commit_author=commit_author,
            status="processing",
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)

        try:
            vcs = self._get_vcs_service(project)
            ref = commit_hash or project.branch

            # 최신 커밋 정보 조회 (commit_hash 없는 경우)
            if not commit_hash:
                latest = await vcs.get_latest_commit(project.repo_owner, project.repo_name, project.branch)
                if latest:
                    snapshot.commit_hash = latest.get("sha") or latest.get("id", "unknown")
                    snapshot.commit_message = (latest.get("commit", {}).get("message") or latest.get("title", ""))[:500]
                    snapshot.commit_author = (
                        latest.get("commit", {}).get("author", {}).get("name") or
                        latest.get("author_name", "")
                    )
                    ref = snapshot.commit_hash
                    # 브랜치 폴백 시 실제 사용 브랜치를 project에 기록
                    actual_branch = latest.get("_actual_branch")
                    if actual_branch and actual_branch != project.branch:
                        logger.info(f"브랜치 폴백: '{project.branch}' → '{actual_branch}' (저장소 기본 브랜치)")
                        project.branch = actual_branch
                        self.db.commit()

            # 의존성 파일 탐색
            dep_files = await vcs.find_dependency_files(project.repo_owner, project.repo_name, ref)
            logger.info(f"의존성 파일 {len(dep_files)}개 발견: {project.repo_owner}/{project.repo_name}")

            # CPM(Central Package Management) 지원:
            # Directory.Packages.props 사전 로딩 → 버전 맵 생성
            dotnet_parser = next((p for p in PARSERS if hasattr(p, 'parse_version_map')), None)
            version_map = {}
            CPM_FILENAMES = {"directory.packages.props", "packages.props"}
            cpm_files = [f for f in dep_files if f.split("/")[-1].lower() in CPM_FILENAMES]
            csproj_files = [f for f in dep_files if f not in cpm_files]

            if cpm_files and dotnet_parser:
                for cpm_file in cpm_files:
                    cpm_content = await vcs.get_file_content(project.repo_owner, project.repo_name, cpm_file, ref)
                    if cpm_content:
                        vm = dotnet_parser.parse_version_map(cpm_content)
                        version_map.update(vm)
                        logger.info(f"CPM 버전 맵: {cpm_file} → {len(vm)}개 패키지 버전 로딩")

            # 파일별 파싱
            all_libraries: List[ParsedLibrary] = []
            for file_path in csproj_files:
                content = await vcs.get_file_content(project.repo_owner, project.repo_name, file_path, ref)
                if not content:
                    continue
                for parser in PARSERS:
                    if parser.can_parse(file_path):
                        # DotNetParser는 version_map 주입
                        if hasattr(parser, 'parse_version_map') and version_map:
                            parsed = parser.parse(content, source_file=file_path, version_map=version_map)
                        else:
                            parsed = parser.parse(content, source_file=file_path)
                        all_libraries.extend(parsed)
                        logger.info(f"  {file_path}: {len(parsed)}개 라이브러리 파싱")
                        break

            # 중복 제거 (hash_key 기준)
            # 참고: 버전 없는 라이브러리(CPM 방식)도 'unknown'으로 저장
            seen_hashes = set()
            unique_libraries = []
            skip_dup = 0
            logger.info(f"파싱 전체 라이브러리: {len(all_libraries)}개")
            for lib in all_libraries:
                # 완전히 빈 이름만 제외, 버전은 unknown도 허용
                if not lib.name or lib.version == "*":
                    continue
                hash_key = generate_library_hash_key(lib.name, lib.version, lib.ecosystem)
                if hash_key not in seen_hashes:
                    seen_hashes.add(hash_key)
                    unique_libraries.append(lib)
                else:
                    skip_dup += 1
            logger.info(f"중복제거 후: {len(unique_libraries)}개 (중복:{skip_dup}개 제외)")

            # DB 저장 (직접 의존성)
            saved_count = await self._save_libraries(project_id, snapshot.id, unique_libraries)

            # 전이 의존성 수집 (deps.dev API)
            transitive_count = 0
            try:
                direct_lib_dicts = [
                    {"name": lib.name, "version": lib.version, "ecosystem": lib.ecosystem}
                    for lib in unique_libraries if lib.is_direct
                ]
                if direct_lib_dicts:
                    logger.info(f"전이 의존성 수집 시작: {len(direct_lib_dicts)}개 직접 의존성")

                    # BOM 컨텍스트 자동 감지 (Spring Boot 생태계)
                    # spring-boot-gradle-plugin 또는 spring-boot-starter-parent 버전으로 BOM 추론
                    bom_context = None
                    BOM_TRIGGERS = (
                        "org.springframework.boot:spring-boot-gradle-plugin",
                        "org.springframework.boot:spring-boot-starter-parent",
                    )
                    for lib in unique_libraries:
                        if lib.name in BOM_TRIGGERS and lib.version not in ("managed", "unknown", ""):
                            bom_context = {
                                "name": "org.springframework.boot:spring-boot-dependencies",
                                "version": lib.version,
                                "system": "MAVEN",
                            }
                            logger.info(f"BOM 컨텍스트 감지: spring-boot-dependencies@{lib.version}")
                            break

                    deps_client = DepsDevClient()
                    dep_trees, resolved_version_map = await deps_client.get_all_transitive(
                        direct_lib_dicts, bom_context=bom_context
                    )

                    # managed 버전 라이브러리를 실제 해소 버전으로 업데이트
                    if resolved_version_map:
                        upgraded = await self._upgrade_managed_versions(
                            project_id, snapshot.id, unique_libraries, resolved_version_map
                        )
                        logger.info(f"managed 버전 업그레이드: {upgraded}개 라이브러리 실제 버전으로 교체")

                    transitive_count = await self._save_dependency_trees(
                        snapshot.id, dep_trees
                    )
                    logger.info(f"전이 의존성 저장: {transitive_count}개")
            except Exception as te:
                logger.warning(f"전이 의존성 수집 부분 실패 (무시): {te}")

            # 스냅샷 완료 처리
            snapshot.status = "done"
            snapshot.library_count = saved_count + transitive_count
            project.last_analyzed_at = datetime.utcnow()
            self.db.commit()

            logger.info(
                f"분석 완료: {project.name} - 직접 {saved_count}개 / 전이 {transitive_count}개 라이브러리 저장"
            )

            # Service C에 분석 트리거
            await self._notify_analyzer(project_id, snapshot.id)

            return snapshot

        except Exception as e:
            logger.error(f"프로젝트 분석 실패 (project_id={project_id}): {e}", exc_info=True)
            snapshot.status = "failed"
            snapshot.error_message = str(e)[:500]
            self.db.commit()
            return snapshot

    async def _save_libraries(
        self,
        project_id: int,
        snapshot_id: int,
        libraries: List[ParsedLibrary],
    ) -> int:
        """직접 의존성 라이브러리 DB 저장 (upsert)"""
        saved = 0
        for lib in libraries:
            hash_key = generate_library_hash_key(lib.name, lib.version, lib.ecosystem)
            purl = generate_purl(lib.name, lib.version, lib.ecosystem)

            # Library 마스터 upsert
            db_lib = self.db.query(Library).filter(Library.hash_key == hash_key).first()
            if not db_lib:
                db_lib = Library(
                    name=lib.name,
                    version=lib.version,
                    ecosystem=lib.ecosystem,
                    hash_key=hash_key,
                    purl=purl,
                )
                self.db.add(db_lib)
                self.db.flush()

            # ProjectLibrary 매핑 저장
            proj_lib = ProjectLibrary(
                project_id=project_id,
                snapshot_id=snapshot_id,
                library_id=db_lib.id,
                is_direct=lib.is_direct,
                source_file=lib.source_file,
                dependency_path=lib.dependency_path,
            )
            self.db.add(proj_lib)
            saved += 1

        self.db.commit()
        return saved

    def _upsert_library(self, name: str, version: str, ecosystem: str) -> Library:
        """라이브러리 마스터 upsert 헬퍼"""
        hash_key = generate_library_hash_key(name, version, ecosystem)
        db_lib = self.db.query(Library).filter(Library.hash_key == hash_key).first()
        if not db_lib:
            purl = generate_purl(name, version, ecosystem)
            db_lib = Library(
                name=name, version=version, ecosystem=ecosystem,
                hash_key=hash_key, purl=purl,
            )
            self.db.add(db_lib)
            self.db.flush()
        return db_lib

    async def _upgrade_managed_versions(
        self,
        project_id: int,
        snapshot_id: int,
        parsed_libraries: List,
        resolved_version_map: Dict[str, str],
    ) -> int:
        """
        managed 버전으로 저장된 Library를 BOM 해소된 실제 버전으로 교체.

        처리 흐름:
        1. 기존 managed Library row 조회
        2. 실제 버전으로 새 Library upsert (없으면 생성)
        3. ProjectLibrary.library_id 를 새 Library id로 교체
        4. 기존 managed Library row는 그대로 유지 (다른 스냅샷 참조 가능)
        """
        upgraded = 0
        for lib in parsed_libraries:
            if lib.version not in ("managed", "unknown", ""):
                continue
            resolved_ver = resolved_version_map.get(lib.name)
            if not resolved_ver:
                continue

            # 1) 기존 managed Library 조회
            old_hash = generate_library_hash_key(lib.name, lib.version, lib.ecosystem)
            old_lib = self.db.query(Library).filter(Library.hash_key == old_hash).first()
            if not old_lib:
                continue

            # 2) 실제 버전으로 새 Library upsert
            new_lib = self._upsert_library(lib.name, resolved_ver, lib.ecosystem)

            # 3) 이 스냅샷의 ProjectLibrary 레코드를 새 library_id로 교체
            proj_libs = self.db.query(ProjectLibrary).filter(
                ProjectLibrary.snapshot_id == snapshot_id,
                ProjectLibrary.library_id == old_lib.id,
            ).all()
            for pl in proj_libs:
                pl.library_id = new_lib.id

            logger.info(
                f"버전 교체: {lib.name} managed → {resolved_ver} "
                f"(library_id {old_lib.id} → {new_lib.id})"
            )
            upgraded += 1

        if upgraded:
            self.db.flush()
        return upgraded

    async def _save_dependency_trees(
        self,
        snapshot_id: int,
        dep_trees: List[DepsDependency],
    ) -> int:
        """
        전이 의존성 트리를 library_dependencies 테이블에 저장
        Adjacency List 방식: parent_lib_id → child_lib_id
        """
        saved = 0
        seen_relations: set = set()

        def save_node(
            node: DepsDependency,
            parent_db_id: int,
        ):
            nonlocal saved
            # 자식 노드를 Library 마스터에 upsert
            child_lib = self._upsert_library(node.name, node.version, node.ecosystem)

            # 중복 관계 방지
            rel_key = (snapshot_id, parent_db_id, child_lib.id)
            if rel_key in seen_relations:
                return
            seen_relations.add(rel_key)

            dep = LibraryDependency(
                snapshot_id=snapshot_id,
                parent_lib_id=parent_db_id,
                child_lib_id=child_lib.id,
                depth=node.depth,
                dependency_type=node.dep_type,
                scope="transitive" if node.depth > 0 else "direct",
            )
            self.db.add(dep)
            saved += 1

            # 재귀적으로 자식 처리
            for child in node.children:
                save_node(child, child_lib.id)

        for tree in dep_trees:
            # 루트 노드(직접 의존성) Library 조회
            root_lib = self._upsert_library(tree.name, tree.version, tree.ecosystem)
            # 루트의 자식들 저장 (루트 자신은 project_libraries에 이미 있음)
            for child in tree.children:
                save_node(child, root_lib.id)

        self.db.commit()
        return saved

    async def _notify_analyzer(self, project_id: int, snapshot_id: int):
        """Service C에 분석 트리거 알림"""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                await client.post(
                    f"{settings.service_c_url}/api/v1/analyze",
                    json={"project_id": project_id, "snapshot_id": snapshot_id},
                )
        except Exception as e:
            logger.warning(f"Service C 알림 실패 (무시): {e}")
