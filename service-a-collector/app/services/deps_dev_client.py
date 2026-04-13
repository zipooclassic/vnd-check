"""
deps.dev API 클라이언트 - 전이 의존성 재귀 수집
Google Open Source Insights API (deps.dev) v3 활용
지원 생태계: maven, gradle, npm, pypi, go, gem, nuget

[API 구조]
 - /systems/{SYSTEM}/packages/{NAME}/versions/{VERSION}:dependencies
 - 응답: { nodes: [{versionKey, relation}...], edges: [{fromNode, toNode}...] }
 - relation: SELF | DIRECT | INDIRECT
 - edges: 인접 리스트 형태로 직접 부모→자식 관계만 포함
"""
import asyncio
import logging
from typing import List, Optional, Dict, Any, Set
import httpx

logger = logging.getLogger("vnd-collector.depsDev")

DEPS_DEV_BASE = "https://api.deps.dev/v3"
MAX_DEPTH = 5          # 최대 재귀 깊이
MAX_CONCURRENT = 10    # 동시 API 요청 수
REQUEST_TIMEOUT = 20   # 요청 타임아웃(초)

# 내부 ecosystem 값 → deps.dev system 이름 매핑
ECOSYSTEM_TO_SYSTEM: Dict[str, str] = {
    "maven":  "MAVEN",
    "gradle": "MAVEN",   # Gradle 의존성은 Maven Central 기반
    "npm":    "NPM",
    "pypi":   "PYPI",
    "go":     "GO",
    "gem":    "RUBYGEMS",
    "nuget":  "NUGET",
}


class DepsDependency:
    """deps.dev에서 조회한 단일 의존성 정보"""
    __slots__ = ("name", "version", "ecosystem", "dep_type", "depth", "children")

    def __init__(
        self,
        name: str,
        version: str,
        ecosystem: str,
        dep_type: str = "runtime",
        depth: int = 0,
    ):
        self.name = name
        self.version = version
        self.ecosystem = ecosystem
        self.dep_type = dep_type
        self.depth = depth
        self.children: List["DepsDependency"] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "ecosystem": self.ecosystem,
            "dep_type": self.dep_type,
            "depth": self.depth,
            "children": [c.to_dict() for c in self.children],
        }


class DepsDevClient:
    """
    Google deps.dev API v3 클라이언트
    전이 의존성 계층 트리를 비동기로 수집

    [deps.dev API URL 형식]
    GET /v3/systems/{SYSTEM}/packages/{NAME}/versions/{VERSION}:dependencies
    응답 구조:
      nodes[]: [{versionKey: {system, name, version}, relation: SELF|DIRECT|INDIRECT}]
      edges[]: [{fromNode: int, toNode: int, requirement: str}]
    """

    def __init__(self):
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT)
        self._cache: Dict[str, Optional[Dict[str, Any]]] = {}

    def _get_system(self, ecosystem: str) -> Optional[str]:
        """ecosystem → deps.dev system 이름 변환"""
        return ECOSYSTEM_TO_SYSTEM.get(ecosystem.lower())

    def _encode_package(self, name: str, system: str) -> str:
        """패키지명 URL 인코딩 (Maven은 group:artifact → group%3Aartifact)"""
        if system == "MAVEN":
            name = name.replace(":", "%3A")
        return name.replace("/", "%2F").replace("@", "%40")

    async def _fetch_dependency_graph(
        self, client: httpx.AsyncClient, system: str, name: str, version: str
    ) -> Optional[Dict[str, Any]]:
        """
        deps.dev API로 단일 패키지의 의존성 그래프 조회 (캐시 적용)
        반환: {nodes: [...], edges: [...]} 또는 None
        """
        cache_key = f"{system}:{name}:{version}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        encoded_name = self._encode_package(name, system)
        # ⚠️ 올바른 URL: /versions/{version}:dependencies (콜론 방식)
        url = f"{DEPS_DEV_BASE}/systems/{system}/packages/{encoded_name}/versions/{version}:dependencies"

        async with self._semaphore:
            for attempt in range(2):
                try:
                    resp = await client.get(url, timeout=REQUEST_TIMEOUT)
                    if resp.status_code == 404:
                        logger.debug(f"deps.dev 404: {system}/{name}@{version}")
                        self._cache[cache_key] = None
                        return None
                    if resp.status_code == 429:
                        await asyncio.sleep(2 ** attempt)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    self._cache[cache_key] = data
                    return data
                except (httpx.ConnectError, httpx.TimeoutException) as e:
                    if attempt == 0:
                        logger.warning(f"deps.dev 네트워크 오류, 재시도: {system}/{name}@{version} — {e}")
                        await asyncio.sleep(1)
                    else:
                        logger.error(f"deps.dev 최종 실패: {system}/{name}@{version} — {e}")
                        self._cache[cache_key] = None
                        return None
                except Exception as e:
                    logger.warning(f"deps.dev 오류: {system}/{name}@{version} — {e}")
                    self._cache[cache_key] = None
                    return None
        return None

    def _build_tree_from_graph(
        self,
        graph: Dict[str, Any],
        ecosystem: str,
    ) -> "DepsDependency":
        """
        deps.dev 응답(nodes + edges)에서 계층 트리 구성
        nodes[0]이 루트(SELF), edges[]가 인접 리스트
        """
        nodes = graph.get("nodes", [])
        edges = graph.get("edges", [])

        if not nodes:
            return None

        # 루트 노드 (SELF)
        root_vk = nodes[0].get("versionKey", {})
        root = DepsDependency(
            name=root_vk.get("name", ""),
            version=root_vk.get("version", ""),
            ecosystem=ecosystem,
            dep_type="direct",
            depth=0,
        )

        # 인접 리스트 구성: fromNode → [toNode, ...]
        adj: Dict[int, List[int]] = {}
        for edge in edges:
            frm = edge.get("fromNode", -1)
            to = edge.get("toNode", -1)
            if frm >= 0 and to >= 0:
                adj.setdefault(frm, []).append(to)

        # 노드 인덱스 → DepsDependency 객체 생성 (지연)
        node_objs: Dict[int, DepsDependency] = {0: root}

        def get_or_create(idx: int, depth: int) -> DepsDependency:
            if idx in node_objs:
                return node_objs[idx]
            vk = nodes[idx].get("versionKey", {}) if idx < len(nodes) else {}
            rel = nodes[idx].get("relation", "INDIRECT") if idx < len(nodes) else "INDIRECT"
            dep_type = "direct" if rel == "DIRECT" else "transitive"
            child_eco = self._system_to_ecosystem(vk.get("system", "MAVEN"), ecosystem)
            obj = DepsDependency(
                name=vk.get("name", ""),
                version=vk.get("version", ""),
                ecosystem=child_eco,
                dep_type=dep_type,
                depth=depth,
            )
            node_objs[idx] = obj
            return obj

        # BFS로 트리 구성 (선택: 직접 연결만 children에 추가)
        visited: Set[int] = {0}
        queue = [(0, root, 0)]  # (node_idx, parent_dep, depth)
        while queue:
            next_queue = []
            for node_idx, parent_dep, depth in queue:
                if depth >= MAX_DEPTH:
                    continue
                for child_idx in adj.get(node_idx, []):
                    if child_idx in visited:
                        continue
                    visited.add(child_idx)
                    child_dep = get_or_create(child_idx, depth + 1)
                    parent_dep.children.append(child_dep)
                    next_queue.append((child_idx, child_dep, depth + 1))
            queue = next_queue

        return root

    def _system_to_ecosystem(self, system: str, fallback_ecosystem: str) -> str:
        """deps.dev system → 내부 ecosystem 역매핑"""
        reverse = {
            "MAVEN":    "maven",
            "NPM":      "npm",
            "PYPI":     "pypi",
            "GO":       "go",
            "RUBYGEMS": "gem",
            "NUGET":    "nuget",
        }
        return reverse.get(system.upper(), fallback_ecosystem)

    async def get_dependency_tree(
        self, name: str, version: str, ecosystem: str
    ) -> Optional[DepsDependency]:
        """
        단일 라이브러리의 전이 의존성 트리 수집
        반환: DepsDependency 트리 (자식 포함) 또는 None
        """
        system = self._get_system(ecosystem)
        if not system:
            logger.debug(f"deps.dev 미지원 ecosystem: {ecosystem}")
            return None

        if version in ("unknown", "managed", ""):
            logger.debug(f"버전 미확정 스킵: {name}@{version}")
            return None

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            graph = await self._fetch_dependency_graph(client, system, name, version)
            if not graph:
                return None
            return self._build_tree_from_graph(graph, ecosystem)

    async def _resolve_bom_version(
        self,
        client: httpx.AsyncClient,
        name: str,
        system: str,
        bom_name: Optional[str] = None,
        bom_version: Optional[str] = None,
    ) -> Optional[str]:
        """
        BOM/플랫폼 관리 버전 해소:
        1. bom_name+bom_version이 있으면: BOM deps 그래프에서 실제 버전 조회
        2. fallback: stable 최신 버전 (M/RC/beta/alpha 제외)
        """
        # 방법 1: BOM 의존성 그래프에서 찾기
        if bom_name and bom_version:
            bom_graph = await self._fetch_dependency_graph(client, system, bom_name, bom_version)
            if bom_graph:
                nodes = bom_graph.get("nodes", [])
                for node in nodes:
                    vk = node.get("versionKey", {})
                    if vk.get("name", "").lower() == name.lower():
                        found_ver = vk.get("version", "")
                        if found_ver:
                            logger.debug(f"BOM 조회 성공: {name} → {found_ver} (from {bom_name}@{bom_version})")
                            return found_ver

        # 방법 2: fallback - stable 최신 버전
        encoded_name = self._encode_package(name, system)
        url = f"{DEPS_DEV_BASE}/systems/{system}/packages/{encoded_name}"
        try:
            async with self._semaphore:
                resp = await client.get(url, timeout=REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    data = resp.json()
                    versions = data.get("versions", [])
                    if versions:
                        # stable 버전만 (M/RC/beta/alpha/snapshot 제외)
                        UNSTABLE = ("-m", "-rc", "-beta", "-alpha", "-snapshot")
                        stable = [
                            v for v in versions
                            if not any(
                                k in v.get("versionKey", {}).get("version", "").lower()
                                for k in UNSTABLE
                            )
                        ]
                        if stable:
                            latest_ver = stable[-1].get("versionKey", {}).get("version")
                            logger.debug(f"fallback 버전 해소: {name} → {latest_ver} (latest stable)")
                            return latest_ver
        except Exception as e:
            logger.debug(f"BOM fallback 실패: {name} — {e}")
        return None

    async def get_all_transitive(
        self,
        direct_libs: List[Dict[str, str]],
        bom_context: Optional[Dict[str, str]] = None,
    ) -> tuple:
        """
        직접 의존성 목록에서 전체 전이 의존성 트리 병렬 수집
        direct_libs: [{"name": ..., "version": ..., "ecosystem": ...}, ...]
        bom_context: {"name": "org.springframework.boot:spring-boot-dependencies",
                      "version": "1.5.9.RELEASE", "system": "MAVEN"}
                     → managed 버전 해소 시 이 BOM을 우선 참조
        반환: (trees, resolved_version_map)
          - trees: 각 직접 의존성별 DepsDependency 트리 목록
          - resolved_version_map: {name: resolved_version}
            managed 버전이 BOM으로 해소된 라이브러리의 실제 버전 매핑
        """
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            # 1단계: managed 버전 병렬 해소
            resolved_libs = []            # [(name, resolved_ver, ecosystem, system)]
            resolved_version_map = {}     # {name: resolved_version}  ← 신규 반환값
            bom_tasks = []
            bom_meta = []

            bom_name = bom_context.get("name") if bom_context else None
            bom_ver = bom_context.get("version") if bom_context else None
            bom_sys = bom_context.get("system", "MAVEN") if bom_context else "MAVEN"  # noqa: F841

            for lib in direct_libs:
                system = self._get_system(lib["ecosystem"])
                if not system:
                    continue
                version = lib.get("version", "")
                if version in ("unknown", "managed", ""):
                    bom_meta.append((lib, system))
                    bom_tasks.append(
                        self._resolve_bom_version(
                            client, lib["name"], system,
                            bom_name=bom_name,
                            bom_version=bom_ver,
                        )
                    )
                else:
                    resolved_libs.append((lib["name"], version, lib["ecosystem"], system))

            if bom_tasks:
                resolved_versions = await asyncio.gather(*bom_tasks, return_exceptions=True)
                for (lib, system), resolved_ver in zip(bom_meta, resolved_versions):
                    if isinstance(resolved_ver, str) and resolved_ver:
                        logger.info(f"BOM 버전 해소: {lib['name']} managed → {resolved_ver}")
                        resolved_libs.append((lib["name"], resolved_ver, lib["ecosystem"], system))
                        # 해소된 버전 기록 (collector_service에서 DB 업데이트에 사용)
                        resolved_version_map[lib["name"]] = resolved_ver
                    else:
                        logger.debug(f"BOM 버전 해소 실패 (스킵): {lib['name']}")

            # 2단계: 전이 의존성 그래프 병렬 조회
            fetch_tasks = []
            fetch_meta = []
            for name, version, ecosystem, system in resolved_libs:
                fetch_tasks.append(
                    self._fetch_dependency_graph(client, system, name, version)
                )
                fetch_meta.append((name, version, ecosystem))

            if not fetch_tasks:
                return [], resolved_version_map

            graphs = await asyncio.gather(*fetch_tasks, return_exceptions=True)
            trees = []
            for (name, version, ecosystem), graph in zip(fetch_meta, graphs):
                if isinstance(graph, dict) and graph:
                    tree = self._build_tree_from_graph(graph, ecosystem)
                    if tree:
                        trees.append(tree)
                        logger.debug(
                            f"트리 구성: {name}@{version} → {len(tree.children)}개 직접 자식"
                        )
            return trees, resolved_version_map

