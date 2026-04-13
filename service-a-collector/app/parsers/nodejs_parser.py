"""
Service A - Node.js 의존성 파서
지원: package.json, package-lock.json
"""
import json
from typing import List
from app.parsers.base_parser import BaseParser, ParsedLibrary


class NodeJSParser(BaseParser):
    """Node.js 의존성 파서"""

    def can_parse(self, filename: str) -> bool:
        basename = filename.split("/")[-1]
        return basename in ("package.json", "package-lock.json")

    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        basename = source_file.split("/")[-1] if source_file else ""
        if basename == "package-lock.json":
            return self._parse_lock(content, source_file)
        return self._parse_package_json(content, source_file)

    def _parse_package_json(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """package.json 파싱"""
        libs = []
        try:
            data = json.loads(content)
        except Exception:
            return libs

        for section, is_direct in [("dependencies", True), ("devDependencies", False), ("peerDependencies", False)]:
            for name, ver_spec in data.get(section, {}).items():
                version = self._normalize_version(str(ver_spec))
                libs.append(ParsedLibrary(
                    name=name.lower(), version=version, ecosystem="npm",
                    is_direct=is_direct, source_file=source_file,
                ))
        return libs

    def _parse_lock(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """package-lock.json 파싱 (전이 의존성 포함)"""
        libs = []
        try:
            data = json.loads(content)
        except Exception:
            return libs

        # npm v2/v3 lockfile 형식
        packages = data.get("packages", {})
        for pkg_path, pkg_info in packages.items():
            if not pkg_path or pkg_path == "":
                continue
            # node_modules/pkg-name 형식에서 패키지명 추출
            name = pkg_path.replace("node_modules/", "").split("node_modules/")[-1]
            version = pkg_info.get("version", "unknown")
            is_dev = pkg_info.get("dev", False)
            libs.append(ParsedLibrary(
                name=name.lower(), version=version, ecosystem="npm",
                is_direct=not is_dev, source_file=source_file,
            ))
        return libs
