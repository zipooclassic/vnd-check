"""
Service A - 언어별 의존성 파서 기반 클래스
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from dataclasses import dataclass


@dataclass
class ParsedLibrary:
    """파싱된 라이브러리 정보"""
    name: str
    version: str
    ecosystem: str
    is_direct: bool = True
    source_file: str = ""
    dependency_path: str = ""


class BaseParser(ABC):
    """의존성 파서 기반 클래스"""

    @abstractmethod
    def can_parse(self, filename: str) -> bool:
        """해당 파일을 파싱할 수 있는지 확인"""
        pass

    @abstractmethod
    def parse(self, content: str, source_file: str = "") -> List[ParsedLibrary]:
        """파일 내용을 파싱하여 라이브러리 목록 반환"""
        pass

    def _normalize_version(self, version: str) -> str:
        """버전 문자열 정규화 (비교 연산자 제거)"""
        import re
        # ==1.0.0 -> 1.0.0, >=1.0.0 -> 1.0.0 (최소 버전 표현)
        version = version.strip()
        # 정확한 버전만 추출
        match = re.match(r"[=~^<>!]*\s*([0-9][^\s,;]*)", version)
        if match:
            return match.group(1)
        return version
