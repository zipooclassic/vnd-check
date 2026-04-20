# 코딩 표준 및 설계 패턴 (CODING_STANDARDS)

**목적**: 전체 팀의 일관된 코드 품질, 가독성, 유지보수성 확보

**적용 범위**: Python (모든 서비스) / SQL / 문서 (한글) / 설정 파일

---

## 1. Python 코딩 표준

### 1.1 명명 규칙 (Naming Conventions)

| 대상 | 규칙 | 예시 |
|------|------|------|
| **모듈 (파일명)** | snake_case | `github_service.py`, `cpe_matcher.py` |
| **클래스** | PascalCase | `GitHubService`, `ProjectRepository` |
| **함수/메서드** | snake_case | `parse_requirements()`, `get_vulnerabilities()` |
| **상수** | UPPER_SNAKE_CASE | `MAX_RETRIES = 3`, `DEFAULT_TIMEOUT = 30` |
| **프라이빗 멤버** | _leading_underscore | `_internal_cache`, `_validate_token()` |
| **DB 테이블** | snake_case (복수형) | `projects`, `vulnerability_results` |
| **DB 컬럼** | snake_case | `created_at`, `is_direct` |

### 1.2 일반 규칙

#### 1.2.1 줄 길이
- **최대**: 100자 (이상적), 120자 (예외만)
- 도구: `black` 기본값 88자 준수

#### 1.2.2 들여쓰기
- **4칸 스페이스** (탭 금지)
- 자동 포맷팅: `black`, `isort`

#### 1.2.3 공백 규칙
```python
# ✅ 좋음
x = 1 + 2
if condition:
    pass

# ❌ 나쁨
x=1+2
if condition :
    pass
```

#### 1.2.4 임포트 순서 (isort 기본값)
```python
# 1. 표준 라이브러리
import os
import sys
from datetime import datetime
from typing import List, Optional

# 2. 서드파티 라이브러리
import httpx
import sqlalchemy as sa
from fastapi import FastAPI
from pydantic import BaseModel

# 3. 로컬 모듈
from common.models.project import Project
from common.utils.logger import get_logger
```

---

### 1.3 함수/메서드 작성 원칙

#### 1.3.1 단일 책임 원칙 (Single Responsibility)
```python
# ✅ 좋음 (한 가지 책임)
def parse_requirements_txt(file_path: str) -> List[str]:
    """Parse requirements.txt and return list of dependencies."""
    with open(file_path) as f:
        return [line.strip() for line in f if line.strip() and not line.startswith('#')]

# ❌ 나쁨 (여러 책임)
def process_file(file_path: str):
    """Parse, validate, and save to database."""
    # 너무 많은 책임
```

#### 1.3.2 타입 힌팅 (Type Hints) — 필수
```python
# ✅ 필수
def get_project(project_id: int) -> Optional[Project]:
    """Retrieve project by ID."""
    return db.query(Project).filter(Project.id == project_id).first()

def calculate_severity(cvss_score: float) -> str:
    """Map CVSS score to severity level."""
    if cvss_score >= 9.0:
        return "CRITICAL"
    # ...

# ❌ 금지
def get_project(project_id):
    return db.query(Project).filter(Project.id == project_id).first()
```

#### 1.3.3 문서화 (Docstring) — Google 스타일
```python
def fetch_github_repo(owner: str, repo: str, token: Optional[str] = None) -> dict:
    """
    Fetch GitHub repository metadata via GitHub API.
    
    Args:
        owner: Repository owner (username or organization).
        repo: Repository name.
        token: GitHub Personal Access Token. If None, uses public API (rate-limited).
    
    Returns:
        Dictionary containing repository metadata (name, description, url, stars, etc.).
    
    Raises:
        httpx.HTTPError: If API request fails.
        ValueError: If owner/repo is empty.
    
    Example:
        >>> info = fetch_github_repo("anthropics", "anthropic-sdk-python")
        >>> print(info["stargazers_count"])
        1234
    """
    if not owner or not repo:
        raise ValueError("owner and repo must not be empty")
    
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    
    # 실제 구현...
```

#### 1.3.4 에러 처리 — 구조화된 예외 처리
```python
# ✅ 좋음 (구체적, 정보 풍부)
async def analyze_project(project_id: int) -> dict:
    try:
        project = await db.get_project(project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")
        
        libraries = await service_a.get_libraries(project_id)
        if not libraries:
            logger.warning(f"No libraries found for project {project_id}")
            return {"project_id": project_id, "vulnerabilities": []}
        
        results = await service_c.analyze(libraries)
        return {"project_id": project_id, "vulnerabilities": results}
    
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise
    
    except Exception as e:
        logger.critical(f"Unexpected error in analyze_project: {e}", exc_info=True)
        raise

# ❌ 나쁨 (불충분한 에러 처리)
async def analyze_project(project_id: int) -> dict:
    project = db.get_project(project_id)  # 예외 처리 없음
    libraries = service_a.get_libraries(project_id)
    return service_c.analyze(libraries)
```

---

### 1.4 클래스 작성 원칙

#### 1.4.1 SOLID 원칙 준수

**S (Single Responsibility)**
```python
# ✅ 좋음 (한 가지 책임)
class GitHubService:
    """Handle GitHub API interactions only."""
    def __init__(self, token: str):
        self.token = token
    
    def clone_repo(self, owner: str, repo: str) -> str:
        # GitHub API 호출만
        pass

# ❌ 나쁨 (여러 책임)
class GitHubService:
    def clone_repo(self, owner: str, repo: str):
        # GitHub API
        pass
    
    def parse_dependencies(self, path: str):
        # 의존성 파싱 (책임 분리 필요)
        pass
    
    def save_to_db(self, data: dict):
        # DB 저장 (책임 분리 필요)
        pass
```

**O (Open/Closed)**
```python
# ✅ 좋음 (확장에 열려있음, 수정에 닫혀있음)
class DependencyParser(ABC):
    @abstractmethod
    def parse(self, file_path: str) -> List[Dependency]:
        pass

class PythonParser(DependencyParser):
    def parse(self, file_path: str) -> List[Dependency]:
        # Python 특화 구현
        pass

# 새로운 파서 추가 = 기존 코드 수정 없음

# ❌ 나쁨 (수정에 열려있음)
def parse_dependencies(file_path: str, language: str) -> List[Dependency]:
    if language == "python":
        # Python 파싱
        pass
    elif language == "nodejs":
        # Node.js 파싱
        pass
    # 새 언어 추가 = 이 함수 수정 필수
```

**L (Liskov Substitution)**
```python
# ✅ 좋음 (하위 클래스가 상위 클래스를 완벽히 대체)
class CacheBackend(ABC):
    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        pass
    
    @abstractmethod
    async def set(self, key: str, value: str, ttl: int):
        pass

class MemoryCache(CacheBackend):
    async def get(self, key: str) -> Optional[str]:
        # 메모리 캐시 로직
        pass
    
    async def set(self, key: str, value: str, ttl: int):
        # 메모리 캐시 저장
        pass

# MemoryCache를 CacheBackend처럼 사용 가능
cache: CacheBackend = MemoryCache()
```

**I (Interface Segregation)**
```python
# ❌ 나쁨 (팔방미인 인터페이스)
class VulnerabilityService(ABC):
    @abstractmethod
    def analyze(self, project_id: int): pass
    @abstractmethod
    def generate_advice(self, cve_id: str): pass
    @abstractmethod
    def send_notification(self, user_id: int): pass

# ✅ 좋음 (분리된 인터페이스)
class AnalysisService(ABC):
    @abstractmethod
    def analyze(self, project_id: int): pass

class AdviceService(ABC):
    @abstractmethod
    def generate_advice(self, cve_id: str): pass

class NotificationService(ABC):
    @abstractmethod
    def send_notification(self, user_id: int): pass
```

**D (Dependency Inversion)**
```python
# ✅ 좋음 (추상화에 의존)
class AnalyzerService:
    def __init__(self, osv_client: OSVClient, cache: CacheBackend):
        self.osv = osv_client  # 인터페이스
        self.cache = cache     # 인터페이스
    
    async def analyze(self, purl: str) -> dict:
        # osv, cache의 구체적 구현은 몰라도 됨
        pass

# ❌ 나쁨 (구체적 구현에 의존)
class AnalyzerService:
    def __init__(self):
        self.osv = OSVDevHTTPClient()  # 구체적 구현
        self.cache = RedisCache()      # 구체적 구현
```

#### 1.4.2 생성자 패턴
```python
# ✅ 좋음
class ProjectRepository:
    def __init__(self, db_session: AsyncSession):
        self.db = db_session
    
    async def get_by_id(self, project_id: int) -> Optional[Project]:
        return await self.db.get(Project, project_id)

# ❌ 나쁨
class ProjectRepository:
    def __init__(self):
        # DB 연결 내부에서 (테스트 불가)
        self.db = get_db()
```

---

### 1.5 주석 및 로깅

#### 1.5.1 주석 원칙
- **WHY를 설명** (WHAT이 아님)
- **필요할 때만** (자명한 코드는 주석 불필요)
- **최대 1줄** (멀티라인 주석은 설계 문제)

```python
# ✅ 좋음
def should_retry(attempt: int, max_retries: int) -> bool:
    # Exponential backoff: 2^attempt seconds (max 60s)
    # Prevents thundering herd in distributed system
    return attempt < max_retries

# ❌ 나쁨
def should_retry(attempt: int, max_retries: int) -> bool:
    # Check if attempt is less than max retries
    # If so, return True, else return False
    return attempt < max_retries
```

#### 1.5.2 로깅 표준

```python
from common.utils.logger import get_logger

logger = get_logger(__name__)

# ✅ 좋음 (구조화된 로깅)
logger.info("Project analysis started", extra={
    "project_id": project_id,
    "user_id": user_id,
    "timestamp": datetime.now().isoformat()
})

# ❌ 나쁨
print(f"Project {project_id} analysis started")
logger.info(f"Project analysis started for project_id={project_id}")
```

**로그 레벨 가이드**:
- **DEBUG**: 개발 중 디버깅 정보
- **INFO**: 정상적인 흐름 (시작, 완료, 상태 변경)
- **WARNING**: 비정상이지만 계속 실행 가능
- **ERROR**: 에러 발생, 부분 실패
- **CRITICAL**: 시스템 전체 장애 임박

```python
logger.debug(f"Fetching dependencies for project {project_id}")
logger.info(f"Analysis completed: {len(vulnerabilities)} vulnerabilities found")
logger.warning(f"API rate limit approaching: {remaining_calls}/1000")
logger.error(f"Failed to connect to OSV API: {error}")
logger.critical(f"Database connection lost, system shutting down")
```

---

### 1.6 테스트 작성 원칙

#### 1.6.1 단위 테스트 구조 (AAA 패턴)

```python
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_parse_requirements_with_valid_file():
    # Arrange (준비)
    file_content = "requests==2.31.0\nflask>=2.0.0"
    dependencies = ["requests==2.31.0", "flask>=2.0.0"]
    
    # Act (실행)
    parser = PythonParser()
    with patch("builtins.open", mock_open(read_data=file_content)):
        result = parser.parse("requirements.txt")
    
    # Assert (검증)
    assert result == dependencies
    assert len(result) == 2

@pytest.mark.asyncio
async def test_parse_requirements_with_comments():
    # ✅ Edge case 테스트
    file_content = "# Comment\nrequests==2.31.0\n# Another comment"
    parser = PythonParser()
    result = parser.parse_from_string(file_content)
    assert len(result) == 1
    assert result[0].name == "requests"
```

#### 1.6.2 테스트 네이밍
```python
# ✅ 명확함
def test_calculate_severity_with_score_9_5_returns_critical():
    assert calculate_severity(9.5) == "CRITICAL"

def test_get_project_with_nonexistent_id_returns_none():
    assert get_project(99999) is None

# ❌ 불명확함
def test_severity():
    pass

def test_project():
    pass
```

#### 1.6.3 커버리지 기준
- **최소**: 80%
- **목표**: 90%
- **예외**: 외부 API 통합 (60%까지 허용)

---

## 2. FastAPI 설계 패턴

### 2.1 라우터 구조

```
service-a/app/
├── main.py              # FastAPI 앱 진입점
├── config.py            # 설정 (env 변수 관리)
├── database.py          # DB 연결, 세션 관리
├── models/              # SQLAlchemy ORM 모델
│   └── project.py
├── schemas/             # Pydantic 요청/응답 스키마
│   └── project_schema.py
├── api/
│   └── v1/
│       ├── __init__.py
│       ├── projects.py  # 프로젝트 엔드포인트
│       └── webhooks.py  # Webhook 엔드포인트
├── services/            # 비즈니스 로직
│   ├── __init__.py
│   ├── github_service.py
│   └── collector_service.py
└── parsers/             # 특화 로직
    └── python_parser.py
```

### 2.2 엔드포인트 정의

```python
# ✅ 좋음
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])

@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session)
) -> List[ProjectResponse]:
    """
    List all projects with pagination.
    
    - **skip**: Number of records to skip (default: 0)
    - **limit**: Number of records to return (default: 10, max: 100)
    """
    projects = await db.query(Project).offset(skip).limit(limit).all()
    return [ProjectResponse.from_orm(p) for p in projects]

@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project(
    project_id: int = Path(..., gt=0),
    db: AsyncSession = Depends(get_db_session)
) -> ProjectDetailResponse:
    """Get project details by ID."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found"
        )
    return ProjectDetailResponse.from_orm(project)

@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreateRequest,
    db: AsyncSession = Depends(get_db_session)
) -> ProjectResponse:
    """Create a new project."""
    project = Project(**payload.dict())
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.from_orm(project)
```

### 2.3 에러 처리

```python
# ✅ 구조화된 에러 응답
from fastapi import HTTPException, status
from pydantic import BaseModel

class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None

@router.post("")
async def create_project(payload: ProjectCreateRequest, db: AsyncSession = Depends(get_db_session)):
    try:
        # 비즈니스 로직
        project = await service.create_project(payload, db)
        return ProjectResponse.from_orm(project)
    
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    
    except Exception as e:
        logger.error(f"Unexpected error creating project: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )
```

---

## 3. 데이터베이스 설계

### 3.1 모델 정의

```python
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Index
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Project(Base):
    __tablename__ = "projects"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, unique=True)
    description = Column(String(1000), nullable=True)
    repo_url = Column(String(255), nullable=False)
    
    # Relationships
    libraries = relationship("ProjectLibrary", back_populates="project")
    vulnerabilities = relationship("VulnerabilityResult", back_populates="project")
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index("idx_project_name", "name"),
        Index("idx_project_created", "created_at"),
    )

class VulnerabilityResult(Base):
    __tablename__ = "vulnerability_results"
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    library_id = Column(Integer, ForeignKey("libraries.id"), nullable=False)
    cve_id = Column(String(20), nullable=False)
    
    # Relationships
    project = relationship("Project", back_populates="vulnerabilities")
    
    # Metadata
    severity = Column(String(20), nullable=True)  # CRITICAL, HIGH, MEDIUM, LOW
    cvss_score = Column(Float, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Indexes (복합 인덱스로 성능 최적화)
    __table_args__ = (
        Index("idx_vuln_project_cve", "project_id", "cve_id"),
        Index("idx_vuln_severity", "severity"),
    )
```

### 3.2 쿼리 최적화

```python
# ❌ N+1 쿼리 문제
async def get_projects_with_libs(db: AsyncSession):
    projects = await db.query(Project).all()  # 1번
    for project in projects:
        libs = await db.query(ProjectLibrary).filter_by(project_id=project.id).all()  # N번
    # 총 1 + N번

# ✅ JOIN으로 최적화
async def get_projects_with_libs_optimized(db: AsyncSession):
    from sqlalchemy.orm import selectinload
    projects = await db.query(Project).options(selectinload(Project.libraries)).all()  # 2번만
```

---

## 4. 보안 표준

### 4.1 입력 검증

```python
from pydantic import BaseModel, Field, validator

class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Project name")
    repo_url: str = Field(..., regex=r"^https://github\.com/.*", description="GitHub URL")
    
    @validator("name")
    def name_no_sql_injection(cls, v):
        # SQL injection 방지
        if any(char in v for char in ["'", '"', ";", "--"]):
            raise ValueError("Invalid characters in name")
        return v

class Config:
    schema_extra = {
        "example": {
            "name": "my-project",
            "repo_url": "https://github.com/owner/repo"
        }
    }
```

### 4.2 인증/인가

```python
from fastapi.security import HTTPBearer, HTTPAuthCredentials
from jose import jwt, JWTError

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthCredentials = Depends(security)) -> dict:
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=["HS256"]
        )
        user_id: int = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        return {"user_id": user_id, "role": payload.get("role")}
    
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

@router.get("/protected")
async def protected_endpoint(current_user = Depends(get_current_user)):
    return {"message": f"Hello {current_user['user_id']}"}
```

### 4.3 CORS, CSRF, Rate Limiting

```python
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter
from slowapi.util import get_remote_address

app = FastAPI()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,  # ["https://admin.example.com"]
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Rate Limiting
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@limiter.limit("10/minute")
@router.post("/login")
async def login(payload: LoginRequest):
    pass
```

---

## 5. 설정 관리

### 5.1 환경변수 관리

```python
# config.py
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # App
    app_name: str = "VND-Check"
    app_version: str = "4.0.0"
    debug: bool = False
    
    # Database
    database_url: str = "sqlite:///./vnd.db"
    database_pool_size: int = 5
    database_max_overflow: int = 10
    
    # Security
    secret_key: str = Field(..., description="JWT secret key")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    
    # Services
    service_a_url: str = "http://vnd-collector:8001"
    service_b_url: str = "http://vnd-cve-sync:8002"
    service_c_url: str = "http://vnd-analyzer:8003"
    service_d_url: str = "http://vnd-llm-agent:8004"
    
    # External APIs
    osv_dev_api_url: str = "https://api.osv.dev/v1"
    deps_dev_api_url: str = "https://api.deps.dev/v3"
    
    # LLM
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

settings = Settings()
```

---

## 6. 도구 및 자동화

### 6.1 린터, 포매터, 타입 체커

```bash
# pyproject.toml
[tool.black]
line-length = 100
target-version = ["py312"]

[tool.isort]
profile = "black"
line_length = 100

[tool.mypy]
python_version = "3.12"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true

[tool.pytest.ini_options]
minversion = "7.0"
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "--cov=. --cov-report=html --cov-report=term-missing"
```

### 6.2 CI/CD 체크

```yaml
# .github/workflows/test.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: black --check .
      - run: isort --check-only .
      - run: mypy .
      - run: pytest --cov=. --cov-report=xml
      - uses: codecov/codecov-action@v3
```

---

## 7. 문서화

### 7.1 README 구조 (한글)

```markdown
# 서비스명

## 개요
이 서비스는...

## 시작하기

### 요구사항
- Python 3.12
- PostgreSQL 15 (프로덕션)

### 설치
\`\`\`bash
pip install -r requirements.txt
\`\`\`

### 실행
\`\`\`bash
python -m uvicorn app.main:app --reload
\`\`\`

## API 문서
http://localhost:8000/docs

## 환경변수
- `DATABASE_URL`: 데이터베이스 연결 문자열
- `SECRET_KEY`: JWT 시크릿 키

## 기여
[CONTRIBUTING.md](CONTRIBUTING.md) 참조
```

### 7.2 API 문서 (Swagger/OpenAPI)

```python
@router.get(
    "/projects",
    response_model=List[ProjectResponse],
    summary="프로젝트 목록 조회",
    description="모든 프로젝트를 페이지네이션과 함께 조회합니다.",
    tags=["Projects"]
)
async def list_projects(
    skip: int = Query(0, ge=0, description="건너뛸 레코드 수"),
    limit: int = Query(10, ge=1, le=100, description="반환할 레코드 수"),
    db: AsyncSession = Depends(get_db_session)
) -> List[ProjectResponse]:
    """
    프로젝트 목록을 조회합니다.
    
    **권한**: 모든 사용자
    
    **예시 응답**:
    ```json
    [
        {
            "id": 1,
            "name": "my-project",
            "repo_url": "https://github.com/...",
            "created_at": "2026-04-20T10:00:00"
        }
    ]
    ```
    """
    projects = await db.query(Project).offset(skip).limit(limit).all()
    return [ProjectResponse.from_orm(p) for p in projects]
```

---

## 8. 체크리스트

### 코드 작성 전
- [ ] DEV_SPEC.md 읽음
- [ ] 이 문서의 해당 섹션 검토함

### 코드 작성 후
- [ ] Black/isort로 포매팅 (`black . && isort .`)
- [ ] 타입 힌팅 완료 (`mypy .` 통과)
- [ ] 단위 테스트 작성 (80% 커버리지)
- [ ] 모든 lint 통과 (`flake8 .`)
- [ ] 주석은 WHY만 포함
- [ ] 로깅은 구조화됨
- [ ] 에러 처리 완료 (예외 미발생)

### 코드 검토 전 자체 검증
- [ ] 함수는 한 가지 책임만
- [ ] 깊이 중첩 없음 (최대 3단계)
- [ ] 복잡도 낮음 (시각적 스캔 가능)
- [ ] SOLID 원칙 준수
- [ ] 테스트 모두 통과

---

**최종 검토**: Architect  
**다음 갱신**: DEV_SPEC.md 작성 중 필요 시
