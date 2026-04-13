"""
Service A - Go 의존성 파서
지원: go.mod
"""
import re
from typing import List
from app.parsers.base_parser import BaseParser, ParsedLibrary


class GoParser(BaseParser):
    """Go 의존성 파서"""

    def can_parse(self, filename: str) -> bool:
        return filename.split("/")[-1] == "go.mod"

    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        libs = []
        in_require_block = False

        for line in content.splitlines():
            line = line.strip()

            if line.startswith("require ("):
                in_require_block = True
                continue
            if in_require_block and line == ")":
                in_require_block = False
                continue

            # require 블록 내부 또는 단일 require 라인
            if in_require_block or line.startswith("require "):
                dep_line = line.replace("require ", "").strip()
                # 주석 제거
                dep_line = dep_line.split("//")[0].strip()
                if not dep_line:
                    continue

                parts = dep_line.split()
                if len(parts) >= 2:
                    module_path = parts[0]
                    version = parts[1].lstrip("v")  # v1.2.3 -> 1.2.3
                    # indirect 의존성 확인
                    is_direct = "// indirect" not in line

                    libs.append(ParsedLibrary(
                        name=module_path.lower(),
                        version=version,
                        ecosystem="go",
                        is_direct=is_direct,
                        source_file=source_file,
                    ))
        return libs


class RubyParser(BaseParser):
    """Ruby 의존성 파서 - Gemfile 지원"""

    def can_parse(self, filename: str) -> bool:
        return filename.split("/")[-1] in ("Gemfile", "Gemfile.lock")

    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        basename = source_file.split("/")[-1] if source_file else ""
        if basename == "Gemfile.lock":
            return self._parse_gemfile_lock(content, source_file)
        return self._parse_gemfile(content, source_file)

    def _parse_gemfile(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """Gemfile 파싱"""
        libs = []
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("#") or not line.startswith("gem "):
                continue
            match = re.match(r"gem\s+['\"]([^'\"]+)['\"](?:,\s*['\"]([^'\"]+)['\"])?", line)
            if match:
                name = match.group(1).lower()
                version = self._normalize_version(match.group(2) or "unknown")
                libs.append(ParsedLibrary(
                    name=name, version=version, ecosystem="gem",
                    is_direct=True, source_file=source_file,
                ))
        return libs

    def _parse_gemfile_lock(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """Gemfile.lock 파싱"""
        libs = []
        in_gems = False
        for line in content.splitlines():
            if line.strip() == "GEM":
                in_gems = True
                continue
            if in_gems and line.strip() == "":
                in_gems = False
                continue
            if in_gems:
                match = re.match(r"\s{4}([a-zA-Z0-9_\-]+)\s+\(([^)]+)\)", line)
                if match:
                    libs.append(ParsedLibrary(
                        name=match.group(1).lower(),
                        version=match.group(2),
                        ecosystem="gem",
                        is_direct=False,
                        source_file=source_file,
                    ))
        return libs
