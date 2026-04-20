"""저장소 관련 모델"""
import enum


class RepositoryType(str, enum.Enum):
    """저장소 타입"""
    GITHUB = "github"
    GITLAB = "gitlab"
