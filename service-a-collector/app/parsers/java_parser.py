"""
Service A - Java 의존성 파서
지원: pom.xml (Maven), build.gradle / build.gradle.kts (Gradle)
"""
import re
import xml.etree.ElementTree as ET
from typing import List, Dict
from app.parsers.base_parser import BaseParser, ParsedLibrary


class JavaParser(BaseParser):
    """Java/JVM 의존성 파서 (Maven + Gradle)"""

    def can_parse(self, filename: str) -> bool:
        basename = filename.split("/")[-1]
        return basename in ("pom.xml", "build.gradle", "build.gradle.kts")

    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        basename = source_file.split("/")[-1] if source_file else ""
        if basename == "pom.xml":
            return self._parse_pom_xml(content, source_file)
        return self._parse_gradle(content, source_file)

    # ------------------------------------------------------------------
    # Maven (pom.xml)
    # ------------------------------------------------------------------
    def _parse_pom_xml(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """pom.xml 파싱"""
        libs = []
        try:
            content_clean = re.sub(r'\sxmlns[^"]*"[^"]*"', '', content)
            root = ET.fromstring(content_clean)
        except ET.ParseError:
            return libs

        # properties에서 버전 변수 추출
        properties: Dict[str, str] = {}
        props_elem = root.find(".//properties")
        if props_elem is not None:
            for prop in props_elem:
                properties[prop.tag] = prop.text or ""

        def resolve_version(ver: str) -> str:
            """${var} 형식 변수 치환"""
            m = re.match(r'^\$\{(.+)\}$', ver.strip())
            if m:
                return properties.get(m.group(1), "unknown")
            return ver.strip() or "unknown"

        # <parent> 블록 파싱 — Spring Boot BOM 트리거 감지
        # pom.xml에서 spring-boot-starter-parent를 parent로 선언하면
        # 하위 의존성 버전이 BOM 관리됨 → collector_service의 BOM_TRIGGERS에서 감지
        parent_elem = root.find("parent")
        if parent_elem is not None:
            parent_group = (parent_elem.findtext("groupId") or "").strip()
            parent_artifact = (parent_elem.findtext("artifactId") or "").strip()
            parent_version = resolve_version(parent_elem.findtext("version") or "")
            if parent_group and parent_artifact and parent_version not in ("", "unknown"):
                parent_name = f"{parent_group}:{parent_artifact}".lower()
                libs.append(ParsedLibrary(
                    name=parent_name,
                    version=parent_version,
                    ecosystem="maven",
                    is_direct=False,  # 실제 런타임 의존성이 아님 (BOM 감지용)
                    source_file=source_file,
                ))

        # dependencies 추출
        for dep in root.findall(".//dependency"):
            group_id = dep.findtext("groupId", "").strip()
            artifact_id = dep.findtext("artifactId", "").strip()
            version = resolve_version(dep.findtext("version", "unknown") or "unknown")
            scope = dep.findtext("scope", "compile").strip()

            if not group_id or not artifact_id:
                continue

            name = f"{group_id}:{artifact_id}"
            is_direct = scope in ("compile", "provided", "runtime", "")

            # <dependencyManagement> 내의 의존성은 BOM 정의용 — 직접 의존성 아님
            # (현재 findall(".//dependency")가 managedDeps도 포함할 수 있으므로 구분)
            libs.append(ParsedLibrary(
                name=name.lower(), version=version, ecosystem="maven",
                is_direct=is_direct, source_file=source_file,
            ))
        return libs



    # ------------------------------------------------------------------
    # Gradle (build.gradle / build.gradle.kts)
    # ------------------------------------------------------------------
    def _extract_gradle_variables(self, content: str) -> Dict[str, str]:
        """
        buildscript { ext { key = 'value' } } 또는
        ext { key = 'value' } 또는
        val key = "value" (Kotlin DSL) 에서 변수 추출
        """
        variables: Dict[str, str] = {}

        # Groovy DSL: key = 'value' 또는 key = "value" (ext 블록 내외)
        for m in re.finditer(r'(\w+)\s*=\s*[\'"]([^\'"]+)[\'"]', content):
            variables[m.group(1)] = m.group(2)

        # Kotlin DSL: val key = "value" 또는 val key by extra("value")
        for m in re.finditer(r'val\s+(\w+)\s+(?:=|by extra)\s*[\'"]([^\'"]+)[\'"]', content):
            variables[m.group(1)] = m.group(2)

        return variables

    def _resolve_gradle_version(self, version: str, variables: Dict[str, str]) -> str:
        """
        Gradle 버전 변수 치환:
          ${springBootVersion}  또는  $springBootVersion  →  1.5.9.RELEASE
        """
        version = version.strip().strip("'\"")
        # ${var} 형식
        m = re.match(r'^\$\{(\w+)\}$', version)
        if m:
            return variables.get(m.group(1), "unknown")
        # $var 형식 (Groovy/$name)
        m = re.match(r'^\$(\w+)$', version)
        if m:
            return variables.get(m.group(1), "unknown")
        return version or "unknown"

    def _parse_gradle(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """
        build.gradle / build.gradle.kts 파싱
        - 구형 Gradle: compile, runtime, testCompile 등
        - 신형 Gradle: implementation, api, compileOnly, runtimeOnly 등
        - classpath (buildscript 내)
        - ext{} / val 변수 치환
        - ecosystem = "gradle" (Maven과 구분)
        - plugins {} 블록에서 Spring Boot 플러그인 버전 추출
        """
        # 1. 변수 맵 추출
        variables = self._extract_gradle_variables(content)

        # 2. plugins {} 블록에서 Spring Boot 플러그인 버전 추출
        #    id 'org.springframework.boot' version '3.4.2'
        #    id("org.springframework.boot") version "3.4.2"
        libs = []
        PLUGIN_PATTERNS = [
            re.compile(
                r'id\s*[\(\s]["\']org\.springframework\.boot["\']\s*[\)\s]?\s*version\s*["\']([^"\']+)["\']'
            ),
        ]
        spring_boot_plugin_ver = None
        for pat in PLUGIN_PATTERNS:
            m = pat.search(content)
            if m:
                spring_boot_plugin_ver = m.group(1).strip()
                break
        # variables에 springBoot 등의 이름으로 있으면 해소
        if not spring_boot_plugin_ver:
            for pat in [re.compile(r'id\s*[\(\s]["\']org\.springframework\.boot["\']\s*[\)\s]?\s*version\s*\$\{?(\w+)\}?')]:
                m = pat.search(content)
                if m:
                    spring_boot_plugin_ver = variables.get(m.group(1))
                    break

        # Spring Boot 플러그인 버전이 감지되면 BOM 트리거 역할 라이브러리로 저장
        # collector_service의 BOM_TRIGGERS 목록에서 이 이름을 감지함
        if spring_boot_plugin_ver:
            libs.append(ParsedLibrary(
                name="org.springframework.boot:spring-boot-gradle-plugin",
                version=spring_boot_plugin_ver,
                ecosystem="gradle",
                is_direct=False,  # 실제 의존성은 아니므로 직접은 아님
                source_file=source_file,
            ))

        # 3. 의존성 구성 키워드 목록
        CONFIGS = (
            "implementation", "api", "compileOnly", "runtimeOnly",
            "testImplementation", "testCompileOnly", "testRuntimeOnly",
            "annotationProcessor", "kapt",
            # 구형 Gradle
            "compile", "runtime", "testCompile", "provided",
            "providedCompile", "providedRuntime",
            # buildscript
            "classpath",
        )
        cfg = "|".join(CONFIGS)

        seen: set = set()

        # 4. group:artifact:version 형식 (따옴표 단/쌍, 괄호 있음/없음)
        pattern_with_ver = re.compile(
            rf'(?:{cfg})\s*\(?\s*["\']([^"\':\s]+):([^"\':\s]+):([^"\')\s]+)["\']'
        )
        for m in pattern_with_ver.finditer(content):
            group_id = m.group(1).strip()
            artifact_id = m.group(2).strip()
            raw_version = m.group(3).strip()
            version = self._resolve_gradle_version(raw_version, variables)
            name = f"{group_id}:{artifact_id}".lower()
            key = (name, version)
            if key in seen:
                continue
            seen.add(key)
            libs.append(ParsedLibrary(
                name=name, version=version, ecosystem="gradle",
                is_direct=True, source_file=source_file,
            ))

        # 5. group:artifact 형식 (버전 없음 - BOM / Spring Boot 관리)
        pattern_no_ver = re.compile(
            rf'(?:{cfg})\s*\(?\s*["\']([^"\':\s]+):([^"\')\s:]+)["\']'
        )
        for m in pattern_no_ver.finditer(content):
            group_id = m.group(1).strip()
            artifact_id = m.group(2).strip()
            if not group_id or not artifact_id:
                continue
            name = f"{group_id}:{artifact_id}".lower()
            # 이미 버전 있는 것과 중복이면 스킵
            if any(k[0] == name for k in seen):
                continue
            key = (name, "managed")
            if key in seen:
                continue
            seen.add(key)
            libs.append(ParsedLibrary(
                name=name, version="managed",  # BOM 관리 버전임을 표시
                ecosystem="gradle",
                is_direct=True, source_file=source_file,
            ))

        return libs

