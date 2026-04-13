"""
Service A - Python 의존성 파서
지원: requirements.txt, pyproject.toml, Pipfile, setup.py
"""
import re
import sys
from typing import List
from app.parsers.base_parser import BaseParser, ParsedLibrary

# Python 3.11+에서는 tomllib이 표준 라이브러리
if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib


class PythonParser(BaseParser):
    """Python 의존성 파서"""

    SUPPORTED_FILES = {
        "requirements.txt", "requirements-dev.txt", "requirements-test.txt",
        "pyproject.toml", "Pipfile", "setup.py", "setup.cfg",
    }

    def can_parse(self, filename: str) -> bool:
        basename = filename.split("/")[-1]
        return basename in self.SUPPORTED_FILES or basename.startswith("requirements")

    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        basename = source_file.split("/")[-1] if source_file else ""

        if basename == "pyproject.toml":
            return self._parse_pyproject_toml(content, source_file)
        elif basename == "Pipfile":
            return self._parse_pipfile(content, source_file)
        elif basename in ("setup.py", "setup.cfg"):
            return self._parse_setup(content, source_file)
        else:
            return self._parse_requirements_txt(content, source_file)

    def _parse_requirements_txt(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """requirements.txt 파싱"""
        libs = []
        for line in content.splitlines():
            line = line.strip()
            # 주석, 빈 줄, 옵션 제거
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            # 인라인 주석 제거
            line = line.split("#")[0].strip()
            if not line:
                continue

            # 패키지명과 버전 분리 (==, >=, <=, ~=, !=, >)
            match = re.match(r"^([A-Za-z0-9_\-\.]+)\s*([=<>!~^][=<>!~^]?\s*[^\s,;]+)?", line)
            if match:
                name = match.group(1).strip()
                version_spec = match.group(2) or ""
                version = self._normalize_version(version_spec) if version_spec else "unknown"
                if name:
                    libs.append(ParsedLibrary(
                        name=name.lower(),
                        version=version,
                        ecosystem="pypi",
                        is_direct=True,
                        source_file=source_file,
                    ))
        return libs

    def _parse_pyproject_toml(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """pyproject.toml 파싱"""
        libs = []
        try:
            data = tomllib.loads(content)
        except Exception:
            return libs

        # PEP 621 / Poetry 형식
        deps = []
        # [project.dependencies]
        project_deps = data.get("project", {}).get("dependencies", [])
        deps.extend([(d, True) for d in project_deps])
        # [tool.poetry.dependencies]
        poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
        for name, ver in poetry_deps.items():
            if name.lower() == "python":
                continue
            ver_str = ver if isinstance(ver, str) else ver.get("version", "*") if isinstance(ver, dict) else "*"
            deps.append((f"{name}{ver_str}", True))

        for dep_str, is_direct in deps:
            match = re.match(r"^([A-Za-z0-9_\-\.]+)\s*([>=<!\^~].*)?$", str(dep_str).strip())
            if match:
                name = match.group(1).lower()
                version_spec = match.group(2) or ""
                version = self._normalize_version(version_spec) if version_spec else "unknown"
                libs.append(ParsedLibrary(
                    name=name, version=version, ecosystem="pypi",
                    is_direct=is_direct, source_file=source_file,
                ))
        return libs

    def _parse_pipfile(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """Pipfile 파싱 (TOML 형식)"""
        libs = []
        try:
            data = tomllib.loads(content)
        except Exception:
            return libs

        for section, is_direct in [("packages", True), ("dev-packages", False)]:
            for name, ver in data.get(section, {}).items():
                if name.lower() == "python":
                    continue
                ver_str = ver if isinstance(ver, str) else "*"
                version = self._normalize_version(ver_str) if ver_str not in ("*", "") else "unknown"
                libs.append(ParsedLibrary(
                    name=name.lower(), version=version, ecosystem="pypi",
                    is_direct=is_direct, source_file=source_file,
                ))
        return libs

    def _parse_setup(self, content: str, source_file: str) -> List[ParsedLibrary]:
        """setup.py/setup.cfg 파싱 (정규식 기반)"""
        libs = []
        # install_requires = [...] 패턴 추출
        matches = re.findall(r"['\"]([A-Za-z0-9_\-\.]+)\s*([>=<!\^~][^'\"]*)?['\"]", content)
        for name, ver_spec in matches:
            if not name or name.lower() in ("python", "setuptools", "wheel"):
                continue
            version = self._normalize_version(ver_spec) if ver_spec else "unknown"
            libs.append(ParsedLibrary(
                name=name.lower(), version=version, ecosystem="pypi",
                is_direct=True, source_file=source_file,
            ))
        return libs
