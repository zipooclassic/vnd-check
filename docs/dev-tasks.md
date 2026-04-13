# MSA 소스코드 취약점 분석 시스템 - 개발 Task 상세

> 작성일: 2026-02-18  
> 버전: v1.0

---

## 개발 진행 원칙

1. **Python 3.12** 사용, 모든 라이브러리는 2026-02-18 기준 NVD 취약점 미등록 최신 버전
2. **FastAPI** 기반 REST API 서비스 구성
3. **SQLAlchemy 2.x ORM** 사용 (SQLite ↔ PostgreSQL 전환 용이)
4. **Docker Compose** 기반 전체 서비스 통합 기동
5. 각 서비스는 독립적으로 개발/배포 가능한 구조

---

## Phase 0: 프로젝트 기반 구조 설정

### TASK-0-001: 전체 디렉토리 구조 생성

```
vnd-chechk/
├── docs/                          # 문서
│   ├── architecture.md
│   ├── requirements.md
│   └── dev-tasks.md
├── common/                        # 공통 모듈
│   ├── models/                    # 공통 DB 모델
│   ├── schemas/                   # 공통 Pydantic 스키마
│   └── utils/                     # 공통 유틸리티
├── service-a-collector/           # 형상관리 수집 서비스
├── service-b-nvd-sync/            # NVD 취약점 수집 서비스
├── service-c-analyzer/            # 취약점 도출 서비스
├── service-d-llm-agent/           # LLM Agent 연동 서비스
├── service-e-admin/               # 관리자 UI 서비스
│   ├── backend/                   # FastAPI 백엔드
│   └── frontend/                  # React 프론트엔드
├── docker-compose.yml             # 전체 서비스 통합
├── docker-compose.dev.yml         # 개발 환경 오버라이드
├── .env.example                   # 환경변수 예시
└── README.md
```

**산출물**: 디렉토리 구조, .gitignore, README.md 초안

---

### TASK-0-002: 공통 DB 모델 및 마이그레이션 설정

**작업 내용**:
- SQLAlchemy Base 모델 정의
- Alembic 마이그레이션 설정
- 공통 테이블 DDL 작성:
  - `projects` - 프로젝트 정보
  - `project_repositories` - 저장소 정보
  - `project_snapshots` - 형상 스냅샷 이력
  - `libraries` - 라이브러리 마스터
  - `project_libraries` - 프로젝트-라이브러리 매핑
  - `cve_entries` - CVE 기본 정보
  - `cve_cpe_matches` - CVE-CPE 매핑
  - `cve_admin_notes` - CVE 단위 관리자 조치법 (프로젝트 무관 독립)
  - `nvd_sync_history` - NVD 동기화 이력
  - `vulnerability_results` - 취약점 도출 결과
  - `vulnerability_llm_advice` - LLM 조치법
  - `vulnerability_admin_notes` - 관리자 조치법
  - `vulnerability_actions` - 취약점 조치 일정/상태
  - `api_keys` - API Key 관리
  - `users` - 사용자 정보
  - `user_roles` - 권한 관리
  - `audit_logs` - 감사 로그

**산출물**: `common/models/*.py`, `alembic/` 설정

---

### TASK-0-003: Docker Compose 기본 설정

**작업 내용**:
- `docker-compose.yml` 작성 (전체 서비스)
- 각 서비스 Dockerfile 템플릿 작성
- 공유 볼륨 설정 (SQLite DB 파일)
- 내부 네트워크 설정 (`vnd-internal`)
- `.env.example` 작성

**산출물**: `docker-compose.yml`, 각 서비스 `Dockerfile`

---

## Phase 1: Service A - 형상관리 라이브러리 수집 서비스

### TASK-A-001: FastAPI 프로젝트 초기화

**디렉토리**: `service-a-collector/`

```
service-a-collector/
├── app/
│   ├── main.py                    # FastAPI 앱 진입점
│   ├── config.py                  # 설정 관리
│   ├── database.py                # DB 연결
│   ├── api/
│   │   ├── v1/
│   │   │   ├── projects.py        # 프로젝트 API
│   │   │   ├── repositories.py    # 저장소 API
│   │   │   └── webhooks.py        # Webhook 수신 API
│   ├── services/
│   │   ├── github_service.py      # GitHub API 연동
│   │   ├── gitlab_service.py      # GitLab API 연동
│   │   ├── parser_service.py      # 의존성 파일 파서
│   │   └── collector_service.py   # 수집 오케스트레이션
│   ├── parsers/
│   │   ├── python_parser.py       # Python 의존성 파서
│   │   ├── nodejs_parser.py       # Node.js 의존성 파서
│   │   ├── java_parser.py         # Java 의존성 파서
│   │   ├── go_parser.py           # Go 의존성 파서
│   │   └── base_parser.py         # 파서 기본 클래스
│   ├── models/                    # DB 모델
│   └── schemas/                   # Pydantic 스키마
├── requirements.txt
└── Dockerfile
```

**주요 라이브러리**:
- `fastapi==0.115.x`
- `uvicorn[standard]==0.34.x`
- `sqlalchemy==2.0.x`
- `alembic==1.14.x`
- `httpx==0.28.x`
- `gitpython==3.1.x`
- `apscheduler==3.10.x`
- `python-dotenv==1.0.x`
- `pydantic==2.10.x`

---

### TASK-A-002: GitHub/GitLab API 연동 모듈

**작업 내용**:
- `github_service.py`: GitHub REST API v3 연동
  - 저장소 정보 조회
  - 파일 내용 조회 (의존성 파일)
  - 커밋 이력 조회
  - Webhook 등록/삭제
- `gitlab_service.py`: GitLab REST API v4 연동
  - 동일 기능 구현
- 인증 방식: Personal Access Token, OAuth Token

---

### TASK-A-003: 언어별 의존성 파서 구현

**작업 내용**:

| 파서 | 지원 파일 | 주요 라이브러리 |
|------|-----------|----------------|
| Python | requirements.txt, pyproject.toml, Pipfile | `tomllib`, `pip-requirements-parser` |
| Node.js | package.json, package-lock.json | `json` (표준) |
| Java | pom.xml, build.gradle | `xml.etree`, `re` |
| Go | go.mod | `re` |
| Ruby | Gemfile, Gemfile.lock | `re` |
| .NET | *.csproj | `xml.etree` |

**출력 형식**:
```python
{
    "name": "requests",
    "version": "2.31.0",
    "ecosystem": "pypi",
    "is_direct": True,  # 직접 의존성 여부
    "hash_key": "sha256:...",
    "cpe": "cpe:2.3:a:python-requests:requests:2.31.0:*:*:*:*:*:*:*"
}
```

---

### TASK-A-004: 변경 감지 및 저장 로직

**작업 내용**:
- Webhook 수신 엔드포인트 (`POST /webhooks/github`, `POST /webhooks/gitlab`)
- Webhook 서명 검증 (HMAC-SHA256)
- 변경된 파일 목록에서 의존성 파일 필터링
- 스냅샷 생성 및 저장 (commit hash 기준)
- 폴링 스케줄러 (APScheduler, 1시간 주기)

---

### TASK-A-005: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | /api/v1/projects | 프로젝트 목록 |
| POST | /api/v1/projects | 프로젝트 등록 |
| GET | /api/v1/projects/{id} | 프로젝트 상세 |
| PUT | /api/v1/projects/{id} | 프로젝트 수정 |
| DELETE | /api/v1/projects/{id} | 프로젝트 삭제 |
| POST | /api/v1/projects/{id}/analyze | 수동 분석 트리거 |
| GET | /api/v1/projects/{id}/libraries | 라이브러리 목록 |
| GET | /api/v1/projects/{id}/snapshots | 스냅샷 이력 |
| POST | /webhooks/github | GitHub Webhook 수신 |
| POST | /webhooks/gitlab | GitLab Webhook 수신 |
| GET | /health | 헬스체크 |

---

## Phase 2: Service B - NVD 취약점 수집 서비스

### TASK-B-001: FastAPI 프로젝트 초기화

**디렉토리**: `service-b-nvd-sync/`

```
service-b-nvd-sync/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── nvd.py                 # NVD 동기화 API
│   │   └── cve.py                 # CVE 조회 API
│   ├── services/
│   │   ├── nvd_api_service.py     # NVD API 클라이언트
│   │   ├── sync_service.py        # 동기화 오케스트레이션
│   │   └── scheduler_service.py   # 스케줄러
│   └── models/
├── requirements.txt
└── Dockerfile
```

---

### TASK-B-002: NVD API 연동 모듈

**작업 내용**:
- NVD REST API v2.0 클라이언트 구현
  - Base URL: `https://services.nvd.nist.gov/rest/json/cves/2.0`
  - 페이지네이션 처리 (startIndex, resultsPerPage)
  - Rate Limit 처리 (API Key 유무에 따라 다름)
  - 재시도 로직 (지수 백오프)
- 파라미터:
  - 전체 수집: 파라미터 없음 (전체 조회)
  - 증분 수집: `lastModStartDate`, `lastModEndDate`

---

### TASK-B-003: CVE 데이터 파싱 및 저장

**저장 데이터**:
```python
CVEEntry:
    cve_id: str           # CVE-2024-XXXXX
    description: str      # 취약점 설명
    cvss_v3_score: float  # CVSS v3 Score
    cvss_v3_vector: str   # CVSS v3 Vector String
    cvss_v4_score: float  # CVSS v4 Score (있는 경우)
    severity: str         # CRITICAL/HIGH/MEDIUM/LOW/NONE
    published_date: datetime
    last_modified_date: datetime
    cwe_ids: list[str]    # CWE-XXX
    reference_urls: list[str]

CVECPEMatch:
    cve_id: str
    cpe_uri: str          # cpe:2.3:a:vendor:product:version:...
    version_start_including: str
    version_start_excluding: str
    version_end_including: str
    version_end_excluding: str
```

---

### TASK-B-004: 스케줄러 설정

**작업 내용**:
- APScheduler 기반 야간 스케줄러
- 기본 실행 시간: 매일 02:00 KST
- 동기화 이력 저장 (시작/완료/실패 시간, 수집 건수)
- 수동 동기화 트리거 API

---

### TASK-B-005: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/sync/full | 전체 NVD 동기화 트리거 |
| POST | /api/v1/sync/incremental | 증분 동기화 트리거 |
| GET | /api/v1/sync/history | 동기화 이력 조회 |
| GET | /api/v1/cves | CVE 목록 조회 (검색/필터) |
| GET | /api/v1/cves/{cve_id} | CVE 상세 조회 |
| GET | /api/v1/cves/search | 라이브러리명/버전 기반 CVE 검색 |
| GET | /health | 헬스체크 |

---

## Phase 3: Service C - 취약점 도출 서비스

### TASK-C-001: FastAPI 프로젝트 초기화

**디렉토리**: `service-c-analyzer/`

```
service-c-analyzer/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── analysis.py            # 분석 실행 API
│   │   └── vulnerabilities.py     # 취약점 조회 API
│   ├── services/
│   │   ├── analyzer_service.py    # 취약점 도출 오케스트레이션
│   │   ├── cpe_matcher.py         # CPE 매핑 엔진
│   │   ├── version_comparator.py  # 버전 비교 로직
│   │   ├── llm_client.py          # Service D 클라이언트
│   │   └── collector_client.py    # Service A 클라이언트
│   └── models/
├── requirements.txt
└── Dockerfile
```

---

### TASK-C-002: CPE 매핑 엔진 구현

**작업 내용**:
- 라이브러리명 → CPE URI 변환 로직
  - 패키지 생태계별 CPE 패턴 매핑 테이블
  - NVD CPE Dictionary API 활용
- 버전 범위 비교 알고리즘
  - semver 파싱 (`packaging` 라이브러리 활용)
  - 버전 범위 표현식 처리 (>=, <=, >, <)
- PURL(Package URL) 기반 보완 매핑

---

### TASK-C-003: 취약점 도출 및 저장 로직

**작업 내용**:
- 프로젝트별 라이브러리 목록 조회 (Service A DB)
- 라이브러리별 CVE 매핑 (Service B DB)
- 취약점 결과 저장:
  - 프로젝트 ID, 라이브러리 ID, CVE ID
  - 분석 시점, 분석 버전
  - 매핑 신뢰도 점수
- Service D 호출하여 LLM 조치법 저장

---

### TASK-C-004: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/analysis/run | 전체 분석 실행 |
| POST | /api/v1/analysis/run/{project_id} | 특정 프로젝트 분석 |
| GET | /api/v1/analysis/history | 분석 이력 조회 |
| GET | /api/v1/vulnerabilities | 취약점 목록 조회 |
| GET | /api/v1/vulnerabilities/{id} | 취약점 상세 조회 |
| GET | /api/v1/vulnerabilities/project/{project_id} | 프로젝트별 취약점 |
| PATCH | /api/v1/vulnerabilities/{id}/status | 취약점 상태 변경 |
| PATCH | /api/v1/vulnerabilities/{id}/assignee | 담당자 지정 |
| POST | /api/v1/vulnerabilities/{id}/notes | 관리자 조치법 등록 |
| GET | /health | 헬스체크 |

---

## Phase 4: Service D - LLM Agent 연동 서비스

### TASK-D-001: FastAPI 프로젝트 초기화

**디렉토리**: `service-d-llm-agent/`

```
service-d-llm-agent/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── api/v1/
│   │   └── llm.py                 # LLM 조치법 생성 API
│   ├── services/
│   │   ├── llm_service.py         # LLM 오케스트레이션
│   │   ├── openai_provider.py     # OpenAI 연동
│   │   ├── anthropic_provider.py  # Anthropic 연동
│   │   ├── cache_service.py       # 응답 캐싱
│   │   └── prompt_builder.py      # 프롬프트 생성
│   └── models/
├── requirements.txt
└── Dockerfile
```

**주요 라이브러리**:
- `openai==1.x` (최신 안전 버전)
- `anthropic==0.x` (최신 안전 버전)

---

### TASK-D-002: LLM 프롬프트 설계

**조치법 생성 프롬프트 구조**:
```
시스템 프롬프트: 보안 전문가 역할 부여
사용자 프롬프트:
  - CVE ID 및 설명
  - CVSS Score 및 심각도
  - 영향 받는 라이브러리 및 버전
  - 요청 항목:
    1. 취약점 영향 분석
    2. 권장 업그레이드 버전
    3. 패치 적용 방법
    4. 임시 완화 방법 (패치 불가 시)
    5. 참고 자료
```

---

### TASK-D-003: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/advice | 취약점 조치법 생성 |
| GET | /api/v1/advice/{cve_id} | 캐시된 조치법 조회 |
| DELETE | /api/v1/advice/{cve_id}/cache | 캐시 삭제 |
| GET | /api/v1/providers | 사용 가능한 LLM 제공자 목록 |
| GET | /health | 헬스체크 |

---

## Phase 5: Service E - 관리자 UI 서비스

### TASK-E-001: 백엔드 FastAPI 초기화

**디렉토리**: `service-e-admin/backend/`

```
service-e-admin/backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── auth/
│   │   ├── jwt.py                 # JWT 인증
│   │   └── dependencies.py        # 인증 의존성
│   ├── api/v1/
│   │   ├── auth.py                # 로그인/로그아웃
│   │   ├── projects.py            # 프로젝트 관리 API
│   │   ├── api_keys.py            # API Key 관리 API
│   │   ├── vulnerabilities.py     # 취약점 관리 API (프로젝트 기반)
│   │   ├── cve.py                 # NVD CVE 독립 조회/조치법 관리 API
│   │   ├── users.py               # 사용자 관리 API
│   │   └── dashboard.py           # 대시보드 API
│   └── services/
│       ├── project_service.py
│       ├── api_key_service.py
│       ├── vulnerability_service.py
│       └── cve_service.py         # CVE 조회 및 조치법 관리 서비스
├── requirements.txt
└── Dockerfile
```

---

### TASK-E-002: 프론트엔드 React 초기화

**디렉토리**: `service-e-admin/frontend/`

**기술 스택**:
- React 18 + TypeScript
- Vite 6 (빌드 도구)
- React Router v6 (라우팅)
- Axios (HTTP 클라이언트)
- Recharts (차트)
- React Query (서버 상태 관리)

**주요 페이지**:

| 페이지 | 경로 | 설명 |
|--------|------|------|
| 로그인 | `/login` | JWT 인증 |
| 대시보드 | `/` | 취약점 현황 요약 |
| 프로젝트 목록 | `/projects` | 프로젝트 목록/검색 |
| 프로젝트 상세 | `/projects/:id` | 상세 + 라이브러리 + 취약점 요약 |
| 프로젝트 등록/수정 | `/projects/new`, `/projects/:id/edit` | CRUD |
| API Key 관리 | `/api-keys` | Key 목록/등록/수정/삭제 |
| 취약점 목록 | `/vulnerabilities` | 전체 취약점 목록 |
| 취약점 상세 | `/vulnerabilities/:id` | 상세 + LLM조치법 + 관리자조치법 |
| **NVD CVE 목록** | `/cve` | NVD 수집 CVE 전체 목록 조회/검색 |
| **NVD CVE 상세** | `/cve/:cve_id` | CVE 상세 + LLM 조치법 + 관리자 조치법 |
| **NVD 동기화 현황** | `/nvd-sync` | NVD 수집 이력 조회 및 수동 동기화 트리거 |
| 사용자 관리 | `/users` | 사용자/권한 관리 |
| 감사 로그 | `/audit-logs` | 시스템 감사 로그 |

---

### TASK-E-003: 취약점 관리 핵심 화면 구현 (프로젝트 기반)

**취약점 목록 화면 기능**:
- 프로젝트별 필터
- 심각도(Critical/High/Medium/Low) 필터
- 상태(검출/조치예정/조치중/조치완료) 필터
- 담당자 필터
- 페이지네이션

**취약점 상세 화면 기능**:
- CVE 기본 정보 (ID, 설명, CVSS Score, 심각도)
- 영향 받는 라이브러리 정보
- LLM 생성 조치법 (마크다운 렌더링)
- 관리자 조치법 (등록/수정/삭제)
- 조치 상태 변경 (드롭다운)
- 조치 예정일 설정 (날짜 피커)
- 담당자 지정 (사용자 검색/선택)
- 조치 이력 타임라인

---

### TASK-E-004: NVD CVE 데이터 독립 조회 및 조치법 관리 화면 구현

> REQ-E-004 구현. Service B에서 수집한 NVD CVE 원본 데이터를 프로젝트와 무관하게 독립적으로 조회하고 CVE 단위로 조치법을 관리하는 기능입니다.

**백엔드 API 구현** (`cve.py`):

| Method | Path | 설명 |
|--------|------|---------|
| GET | /api/v1/cves | CVE 목록 조회 (검색/필터/페이징) |
| GET | /api/v1/cves/{cve_id} | CVE 상세 조회 |
| GET | /api/v1/cves/{cve_id}/projects | CVE 영향 프로젝트 역방향 조회 |
| GET | /api/v1/cves/{cve_id}/advice | CVE LLM 조치법 조회 (Service D 연동) |
| GET | /api/v1/cves/{cve_id}/notes | CVE 관리자 조치법 목록 조회 |
| POST | /api/v1/cves/{cve_id}/notes | CVE 관리자 조치법 등록 |
| PUT | /api/v1/cves/{cve_id}/notes/{note_id} | CVE 관리자 조치법 수정 |
| DELETE | /api/v1/cves/{cve_id}/notes/{note_id} | CVE 관리자 조치법 삭제 |
| GET | /api/v1/nvd/sync/history | NVD 동기화 이력 조회 |
| POST | /api/v1/nvd/sync/full | NVD 전체 동기화 수동 트리거 |
| POST | /api/v1/nvd/sync/incremental | NVD 증분 동기화 수동 트리거 |

**CVE 목록 화면 기능** (`/cve`):
- CVE ID 직접 검색
- 키워드 검색 (CVE 설명 포함)
- 심각도 필터 (Critical / High / Medium / Low / None)
- CVSS Score 범위 필터 (0.0 ~ 10.0)
- 공개일 기간 필터
- 정렬: 최신 수집일 / CVSS Score / 공개일
- 페이지네이션

**CVE 상세 화면 기능** (`/cve/:cve_id`):
- CVE 기본 정보 (ID, 설명, CVSS Score/Vector, 심각도, CWE, 공개일)
- CPE 정보 (영향 받는 제품/버전 범위)
- 참조 URL 목록
- **LLM 생성 조치법** 탭: Service D 호출 결과 표시 (마크다운 렌더링)
- **관리자 조치법** 탭: 등록된 조치법 목록 + 신규 등록/수정/삭제 기능
- **영향 프로젝트** 탭: 해당 CVE가 영향을 미치는 등록 프로젝트 목록 역방향 조회

**NVD 동기화 현황 화면 기능** (`/nvd-sync`):
- 마지막 동기화 시간/건수/상태 표시
- 동기화 이력 테이블 (시작시간, 완료시간, 수집건수, 성공/실패)
- 전체 동기화 / 증분 동기화 수동 실행 버튼

**DB 모델** (`cve_admin_notes` 테이블):
```python
CVEAdminNote:
    id: int
    cve_id: str           # 연관 CVE ID
    title: str            # 조치법 제목
    content: str          # 조치법 내용 (마크다운)
    author_id: int        # 등록 관리자 ID
    created_at: datetime
    updated_at: datetime
```

---

## Phase 6: 통합 및 Docker 설정

### TASK-F-001: Docker Compose 통합

**docker-compose.yml 서비스 구성**:

```yaml
version: '3.9'
services:
  vnd-collector:      # Service A - 8001
  vnd-nvd-sync:       # Service B - 8002
  vnd-analyzer:       # Service C - 8003
  vnd-llm-agent:      # Service D - 8004
  vnd-admin-api:      # Service E Backend - 8080
  vnd-admin-ui:       # Service E Frontend - 3000

volumes:
  vnd-db-data:        # SQLite DB 파일 공유 볼륨

networks:
  vnd-internal:       # 서비스 간 내부 통신
```

---

### TASK-F-002: 환경변수 설정

**.env.example 주요 항목**:
```
# DB 설정
DATABASE_URL=sqlite:///./vnd.db

# Service 포트
SERVICE_A_PORT=8001
SERVICE_B_PORT=8002
SERVICE_C_PORT=8003
SERVICE_D_PORT=8004
SERVICE_E_API_PORT=8080
SERVICE_E_UI_PORT=3000

# 서비스 간 통신 URL
SERVICE_A_URL=http://vnd-collector:8001
SERVICE_B_URL=http://vnd-nvd-sync:8002
SERVICE_C_URL=http://vnd-analyzer:8003
SERVICE_D_URL=http://vnd-llm-agent:8004

# 보안
SECRET_KEY=your-secret-key-here
ENCRYPTION_KEY=your-encryption-key-here

# NVD API (선택)
NVD_API_KEY=

# LLM API (선택)
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# GitHub/GitLab (선택)
GITHUB_TOKEN=
GITLAB_TOKEN=
```

---

## 개발 우선순위 및 일정 제안

| 단계 | 내용 | 예상 기간 |
|------|------|-----------|
| Phase 0 | 기반 구조 설정 | 1일 |
| Phase 1 | Service A 구현 | 3일 |
| Phase 2 | Service B 구현 | 2일 |
| Phase 3 | Service C 구현 | 3일 |
| Phase 4 | Service D 구현 | 2일 |
| Phase 5 | Service E 구현 | 5일 |
| Phase 6 | 통합 및 테스트 | 2일 |
| **합계** | | **약 18일** |

---

## 라이브러리 버전 목록 (2026-02-18 기준)

| 라이브러리 | 버전 | 용도 |
|-----------|------|------|
| fastapi | 0.115.6 | Web Framework |
| uvicorn | 0.34.0 | ASGI 서버 |
| sqlalchemy | 2.0.37 | ORM |
| alembic | 1.14.1 | DB 마이그레이션 |
| pydantic | 2.10.5 | 데이터 검증 |
| httpx | 0.28.1 | HTTP 클라이언트 |
| apscheduler | 3.10.4 | 스케줄러 |
| python-dotenv | 1.0.1 | 환경변수 |
| python-jose | 3.3.0 | JWT |
| passlib | 1.7.4 | 패스워드 해싱 |
| cryptography | 44.0.0 | 암호화 |
| gitpython | 3.1.44 | Git 연동 |
| openai | 1.59.x | OpenAI API |
| anthropic | 0.42.x | Anthropic API |
| packaging | 24.2 | 버전 파싱 |
| tomllib | (표준) | TOML 파싱 |

---

## 구현 이력 (2026-02-19 이후)

### IMPL-2026-02-19-001: 분석 버튼 분리 및 상태 표시

**배경**: 프로젝트 관리 화면에서 의존성 수집과 취약점 분석이 단일 버튼으로 묶여 있어 혼동 발생

**구현 내용**:
- **📦 의존성** 버튼: Service A (`POST /api/v1/projects/{id}/analyze`) 호출 → 저장소 파일 파싱 후 라이브러리 수집 및 DB 저장
- **🔒 취약점** 버튼: Service C (`POST /api/v1/analyze`) 호출 → 수집된 라이브러리를 NVD CVE와 매핑
- **분석 상태 배지**: 최신 스냅샷 상태를 3초 주기 폴링으로 실시간 표시 (`✅완료` / `⏳분석중` / `❌실패` / `🕐대기중`)

**수정 파일**:
- `service-a-collector/app/services/github_service.py`: GitHub API 401/403 시 토큰 없이 재시도 fallback 추가 (공개 저장소 지원)
- `service-e-admin/backend/app/api/v1/projects.py`: `/analyze`, `/vuln-analyze`, `/snapshots` 엔드포인트 추가
- `service-e-admin/frontend/src/pages/ProjectsPage.tsx`: 버튼 분리, 상태 배지 표시

---

### IMPL-2026-02-19-002: 의존성 분석 결과 팝업 및 엑셀 다운로드

**배경**: 의존성 분석 완료 후 수집된 라이브러리 목록을 화면에서 확인하고 엑셀로 내보낼 방법이 없음

**구현 내용**:

#### 신규 API

| 서비스 | 엔드포인트 | 설명 |
|--------|-----------|------|
| Service A | `GET /api/v1/projects/{id}/libraries` | 라이브러리 목록 (snapshot_id, ecosystem, is_direct, skip, limit 파라미터) |
| Service E | `GET /api/v1/projects/{id}/libraries` | Service A 프록시 |

#### 응답 구조 (Service A `/libraries`)

```json
{
    "project_id": 1,
    "project_name": "my-project",
    "snapshot": {
        "id": 5,
        "commit_hash": "abc1234...",
        "commit_message": "feat: add React",
        "library_count": 42,
        "status": "done",
        "created_at": "2026-02-19T01:00:00"
    },
    "total": 42,
    "items": [
        {
            "name": "requests",
            "version": "2.31.0",
            "ecosystem": "pypi",
            "purl": "pkg:pypi/requests@2.31.0",
            "cpe_uri": "cpe:2.3:a:...",
            "is_direct": true,
            "source_file": "requirements.txt"
        }
    ]
}
```

#### Frontend 구성 (`LibraryResultModal.tsx`)

- **생태계별 통계 배지**: PyPI / npm / Maven 등 클릭 시 필터
- **검색**: 라이브러리명, 버전 실시간 필터
- **직접의존성 필터**: 체크박스로 Direct / Transitive 구분
- **엑셀 다운로드**: SheetJS(`xlsx`) 라이브러리 사용
  - 시트 1: 라이브러리 목록 (No/이름/버전/생태계/유형/소스파일/PURL/CPE)
  - 시트 2: 분석 정보 (프로젝트명/커밋/분석일시 등)
  - 파일명: `{project_name}_libraries_{날짜}.xlsx`

**수정 파일**:
- `service-a-collector/app/api/v1/projects.py`: `GET /{id}/libraries` 엔드포인트 추가
- `service-e-admin/backend/app/api/v1/projects.py`: `GET /{id}/libraries` 프록시 추가
- `service-e-admin/frontend/src/api/client.ts`: `projectsApi.libraries()` 메서드 추가
- `service-e-admin/frontend/src/components/LibraryResultModal.tsx`: 신규 생성
- `service-e-admin/frontend/src/pages/ProjectsPage.tsx`: 📋 결과 버튼 및 모달 통합

**의존성 추가**:
```bash
# Frontend
npm install xlsx   # SheetJS - 엑셀 생성/다운로드
```

#### 사용 순서

1. 프로젝트 목록에서 **📦 의존성** 클릭 → 분석 상태가 `⏳ 분석중`으로 변경
2. 분석 완료 후 상태가 `✅ 완료`로 변경, **📋 결과** 버튼 활성화
3. **📋 결과** 클릭 → 팝업에서 수집된 라이브러리 목록 확인
4. **📥 엑셀 다운로드** 클릭 → `.xlsx` 파일 저장
