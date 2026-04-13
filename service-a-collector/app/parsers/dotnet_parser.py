"""
Service A - .NET (NuGet) 의존성 파서
지원: *.csproj, *.fsproj, Directory.Packages.props (Central Package Management)
"""
import re
import xml.etree.ElementTree as ET
from typing import List, Dict
from app.parsers.base_parser import BaseParser, ParsedLibrary


class DotNetParser(BaseParser):
    """.NET NuGet 의존성 파서 - Central Package Management(CPM) 지원"""

    SUPPORTED_EXT = {".csproj", ".fsproj"}
    CPM_FILES = {"directory.packages.props", "packages.props"}

    def can_parse(self, filename: str) -> bool:
        basename = filename.split("/")[-1]
        base_lower = basename.lower()
        ext = "." + basename.rsplit(".", 1)[-1] if "." in basename else ""
        return ext in self.SUPPORTED_EXT or base_lower in self.CPM_FILES

    def parse_version_map(self, content: str) -> Dict[str, str]:
        """
        Directory.Packages.props 파싱 → {패키지명(소문자): 버전} 맵 반환
        <PackageVersion Include="MediatR" Version="12.5.0" />
        """
        version_map: Dict[str, str] = {}

        # XML 파싱
        try:
            content_clean = re.sub(r'\sxmlns[^"]*"[^"]*"', '', content.lstrip('\ufeff'))
            root = ET.fromstring(content_clean)

            # 프로퍼티 변수 먼저 추출 ($(VarName) 치환용)
            properties: Dict[str, str] = {}
            for prop_group in root.iter("PropertyGroup"):
                for child in prop_group:
                    if child.tag and child.text:
                        properties[child.tag] = child.text.strip()

            def resolve_version(ver: str) -> str:
                """$(Var) 스타일 변수 치환"""
                match = re.match(r'^\$\(([^)]+)\)$', ver.strip())
                if match:
                    var = match.group(1)
                    return properties.get(var, "unknown")
                return ver.strip()

            for pkg in root.iter("PackageVersion"):
                name = pkg.get("Include") or pkg.get("include", "")
                version = pkg.get("Version") or pkg.get("version", "")
                if not version:
                    ver_elem = pkg.find("Version")
                    if ver_elem is not None and ver_elem.text:
                        version = ver_elem.text

                if name and version:
                    version = resolve_version(version)
                    version = self._normalize_version(version)
                    version_map[name.lower()] = version

        except Exception:
            # Regex fallback
            pattern = re.compile(
                r'<PackageVersion\s+Include="([^"]+)"[^>]*Version="([^"]+)"',
                re.IGNORECASE,
            )
            for match in pattern.finditer(content):
                name = match.group(1).strip().lower()
                version = self._normalize_version(match.group(2).strip())
                version_map[name] = version

        return version_map

    def parse(self, content: str, source_file: str = "", version_map: Dict[str, str] = None) -> List[ParsedLibrary]:
        """
        .csproj / .fsproj 파싱
        version_map: {패키지명(소문자): 버전} - CPM 방식 버전 해소용
        """
        # BOM 제거
        content = content.lstrip('\ufeff')
        basename = source_file.split("/")[-1].lower() if source_file else ""

        # Directory.Packages.props → 버전 맵 파싱
        if basename in self.CPM_FILES:
            return []  # 버전 맵 전용 파일 - 라이브러리 목록 없음

        libs = []
        try:
            content_clean = re.sub(r'\sxmlns[^"]*"[^"]*"', '', content)
            root = ET.fromstring(content_clean)
        except ET.ParseError:
            return self._parse_regex(content, source_file, version_map or {})

        for ref in root.iter("PackageReference"):
            name = ref.get("Include") or ref.get("include")
            if not name:
                continue

            version = ref.get("Version") or ref.get("version")
            if not version:
                ver_elem = ref.find("Version")
                if ver_elem is not None and ver_elem.text:
                    version = ver_elem.text

            # CPM: version_map에서 버전 조회
            if not version and version_map:
                version = version_map.get(name.lower(), "unknown")
            elif not version:
                version = "unknown"
            else:
                version = self._normalize_version(version.strip())

            libs.append(ParsedLibrary(
                name=name.strip().lower(),
                version=version,
                ecosystem="nuget",
                is_direct=True,
                source_file=source_file,
            ))
        return libs

    def _parse_regex(self, content: str, source_file: str, version_map: Dict[str, str]) -> List[ParsedLibrary]:
        """XML 파싱 실패 시 정규식으로 PackageReference 추출"""
        libs = []
        pattern = re.compile(
            r'<PackageReference\s+Include="([^"]+)"(?:[^>]*Version="([^"]+)")?',
            re.IGNORECASE | re.DOTALL,
        )
        for match in pattern.finditer(content):
            name = match.group(1).strip()
            version = match.group(2)
            if not version:
                version = version_map.get(name.lower(), "unknown")
            else:
                version = self._normalize_version(version.strip())
            libs.append(ParsedLibrary(
                name=name.lower(),
                version=version,
                ecosystem="nuget",
                is_direct=True,
                source_file=source_file,
            ))
        return libs
