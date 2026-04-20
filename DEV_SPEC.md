# VND-Check 상세 설계 명세서 (DEV_SPEC)

**작성일**: 2026-04-20  
**버전**: 1.0  
**Architect**: Claude (Opus)  
**상태**: 설계 중 → 검토 대기

---

## 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [기술 스택](#3-기술-스택)
4. [데이터베이스 설계](#4-데이터베이스-설계)
5. [서비스 아키텍처](#5-서비스-아키텍처)
6. [API 설계](#6-api-설계)
7. [Atomic Unit 정의](#7-atomic-unit-정의)
8. [구현 가이드라인](#8-구현-가이드라인)
9. [비기능 요구사항](#9-비기능-요구사항)

---

## 1. 프로젝트 개요

### 1.1 목표
MSA 기반 소스코드 취약점 분석 시스템 전체 구현

**핵심 기능**:
- 형상관리 저장소(GitHub/GitLab) 자동 분석
- 라이브러리 의존성 + 전이 의존성 수집
- CVE 취약점 정보 수집 (CVE List V5)
- 라이브러리 × CVE 매핑 (PURL 기반 OSV.dev)
- LLM 기반 조치법 생성 (OpenAI/Claude)
- 관리자 UI 제공 (AdminLTE)

### 1.2 성공 기준
- ✅ 6개 서비스 모두 정상 작동
- ✅ 단위 테스트 80% 이상 커버리지
- ✅ 전체 E2E 테스트 통과
- ✅ 코드 리뷰 심각/높음 이슈 0건
- ✅ 보안 감사 통과

---

## 2. 전체 아키텍처

### 2.1 시스템 다이어그램

```
┌─────────────────────────────────────────────────────────────┐
│                    Docker Compose Network                   │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐ │
│  │  Service A   │  │  Service B   │  │   Service C      │ │
│  │ 형상관리수집 │  │ CVE 수집     │  │  취약점 도출     │ │
│  │  :8001       │  │  :8002       │  │  :8003           │ │
│  └──────┬───────┘  └──────┬───────┘  └────────┬─────────┘ │
│         │                 │                    │            │
│         └─────────────────┼────────────────────┼────────┐   │
│                           │                    │        │   │
│                    ┌──────▼────────────────────▼──────┐ │   │
│                    │   Shared SQLite DB               │ │   │
│                    │  (PostgreSQL in prod)            │ │   │
│                    └─────────────────────────────────┘ │   │
│                                                        │   │
│  ┌──────────────┐                                      │   │
│  │  Service D   │◄────────────────┐                    │   │
│  │  LLM Agent   │  (Service C 호출)│                    │   │
│  │  :8004       │                 │                    │   │
│  └──────────────┘                 │                    │   │
│                                    │                    │   │
│  ┌──────────────────────────────────────────────────┐  │   │
│  │              Service E                           │  │   │
│  │  Admin UI (FastAPI + Jinja2 + AdminLTE)          │  │   │
│  │  :8080                                           │  │   │
│  │  (Service A/B/C/D 모두 호출)                      │  │   │
│  └──────────────────────────────────────────────────┘  │   │
│                                                        ▲   │
└────────────────────────────────────────────────────────┼───┘
                                                         │
外部 연동:
  - GitHub API / GitLab API (Service A)
  - CVE List V5 GitHub (Service B)
  - OSV.dev API (Service C)
  - deps.dev API (Service A)
  - OpenAI / Claude API (Service D)
```

### 2.2 데이터 흐름

```
GitHub/GitLab 저장소
        │
        ▼
   [Service A]
  라이브러리 수집
        │
        ├─→ deps.dev API (전이 의존성)
        │
        ▼
    SQLite DB
  ┌─────────────┐
  │ projects    │
  │ libraries   │
  │ ...         │
  └─────────────┘
        │
        ├─→ [Service C]
        │   취약점 도출
        │   │
        │   ├─→ [Service B] CVE 조회
        │   │
        │   ├─→ OSV.dev PURL 매핑
        │   │
        │   └─→ [Service D] LLM 조치법
        │
        └─→ [Service E]
            관리자 UI

CVE List V5 (GitHub)
        │
        ▼
   [Service B]
  CVE 데이터 수집
        │
        ▼
    SQLite DB
  ┌─────────────┐
  │ cve_entries │
  │ ...         │
  └─────────────┘
        │
        └─→ [Service E]
            UI에서 CVE 조회
```

---

## 3. 기술 스택

### 3.1 언어 및 프레임워크

| 계층 | 기술 | 버전 | 용도 |
|------|------|------|------|
| **Backend** | Python | 3.12 | 모든 서비스 |
| **Web Framework** | FastAPI | 0.115.6 | REST API |
| **ASGI Server** | Uvicorn | 0.34.0 | 서버 |
| **Template** | Jinja2 | 3.x | SSR (Service E) |
| **CSS Framework** | AdminLTE | 3.x | UI 템플릿 |

### 3.2 데이터 및 ORM

| 도구 | 버전 | 용도 |
|------|------|------|
| SQLite | (Python 표준) | 개발 환경 |
| PostgreSQL | 15+ | 프로덕션 |
| SQLAlchemy | 2.0.37 | ORM |
| Alembic | 1.14.1 | DB 마이그레이션 |

### 3.3 검증 및 직렬화

| 도구 | 버전 | 용도 |
|------|------|------|
| Pydantic | 2.10.5 | 요청/응답 검증 |
| Pydantic Settings | 2.7.1 | 환경변수 관리 |

### 3.4 HTTP 클라이언트

| 도구 | 버전 | 용도 |
|------|------|------|
| httpx | 0.28.1 | 비동기 HTTP 요청 |

### 3.5 보안

| 도구 | 버전 | 용도 |
|------|------|------|
| cryptography | 44.0.0 | 암호화 |
| python-jose | 3.3.0 | JWT 토큰 |

### 3.6 일정 및 스케줄

| 도구 | 버전 | 용도 |
|------|------|------|
| APScheduler | 3.10.4 | 백그라운드 작업 |

### 3.7 VCS 및 의존성

| 도구 | 버전 | 용도 |
|------|------|------|
| GitPython | 3.1.44 | Git 연동 |
| packaging | 24.2 | 버전 파싱 |
| tomli | 2.2.1 | TOML 파싱 |

### 3.8 LLM API

| 도구 | 버전 | 용도 |
|------|------|------|
| openai | 1.59.9 | OpenAI API (gpt-4o-mini) |
| anthropic | 0.42.0 | Anthropic Claude API |

### 3.9 컨테이너

| 도구 | 버전 | 용도 |
|------|------|------|
| Docker | 20.10+ | 컨테이너 이미지 |
| Docker Compose | 2.0+ | 다중 서비스 조율 |

---

## 4. 데이터베이스 설계

### 4.1 ER 다이어그램 (텍스트 기반)

```
projects (프로젝트)
  ├─ id (PK)
  ├─ name (고유)
  ├─ repo_url
  ├─ created_at (인덱스)
  └─ updated_at

project_repositories (저장소)
  ├─ id (PK)
  ├─ project_id (FK)
  ├─ repo_name
  └─ url

project_snapshots (형상 스냅샷)
  ├─ id (PK)
  ├─ project_id (FK)
  ├─ commit_hash (인덱스)
  ├─ commit_message
  ├─ status (done/analyzing/failed)
  ├─ library_count
  └─ created_at (인덱스)

libraries (라이브러리 마스터)
  ├─ id (PK)
  ├─ name
  ├─ version
  ├─ ecosystem (pypi/npm/maven/...)
  ├─ purl (고유)
  ├─ cpe_uri
  ├─ hash_key
  └─ created_at (인덱스)

library_dependencies (전이 의존성)
  ├─ id (PK)
  ├─ parent_id (FK to libraries)
  ├─ child_id (FK to libraries)
  ├─ depth (0=직접, 1+=전이)
  └─ created_at

project_libraries (프로젝트-라이브러리 매핑)
  ├─ id (PK)
  ├─ project_id (FK)
  ├─ library_id (FK)
  ├─ snapshot_id (FK)
  ├─ is_direct (T/F)
  └─ source_file

cve_entries (CVE 기본 정보)
  ├─ id (PK)
  ├─ cve_id (고유, 인덱스)
  ├─ description
  ├─ cvss_v3_score
  ├─ cvss_v3_vector
  ├─ severity (CRITICAL/HIGH/...)
  ├─ published_date (인덱스)
  └─ created_at (인덱스)

cve_cpe_matches (CVE-CPE 매핑)
  ├─ id (PK)
  ├─ cve_id (FK)
  ├─ cpe_uri (인덱스)
  ├─ version_start_including
  └─ version_end_including

cve_admin_notes (CVE 관리자 조치법)
  ├─ id (PK)
  ├─ cve_id (FK)
  ├─ title
  ├─ content (마크다운)
  ├─ author_id (FK to users)
  └─ created_at (인덱스)

vulnerability_results (취약점 도출 결과)
  ├─ id (PK)
  ├─ project_id (FK)
  ├─ library_id (FK)
  ├─ cve_id (FK)
  ├─ severity (인덱스)
  ├─ cvss_score
  ├─ status (detected/scheduled/in_progress/fixed)
  ├─ created_at (복합 인덱스: project+cve)
  └─ updated_at

vulnerability_llm_advice (LLM 조치법)
  ├─ id (PK)
  ├─ vulnerability_id (FK)
  ├─ advice_content (마크다운)
  ├─ llm_model (gpt-4o-mini/claude-opus-4-6)
  ├─ generated_at
  └─ created_at

vulnerability_admin_notes (취약점 관리자 조치법)
  ├─ id (PK)
  ├─ vulnerability_id (FK)
  ├─ title
  ├─ content
  ├─ author_id (FK to users)
  └─ created_at (인덱스)

users (사용자)
  ├─ id (PK)
  ├─ email (고유)
  ├─ password_hash
  ├─ full_name
  ├─ role (AP/GOVERNANCE/ADMIN)
  ├─ is_active
  └─ created_at (인덱스)

api_keys (API Key 관리)
  ├─ id (PK)
  ├─ user_id (FK)
  ├─ key_hash (고유)
  ├─ name
  ├─ is_active
  └─ created_at

audit_logs (감사 로그)
  ├─ id (PK)
  ├─ user_id (FK)
  ├─ action (CREATE/UPDATE/DELETE/...)
  ├─ entity_type (Project/Vulnerability/...)
  ├─ entity_id
  ├─ details (JSON)
  └─ created_at (인덱스)

nvd_sync_history (NVD 동기화 이력)
  ├─ id (PK)
  ├─ sync_type (FULL/INCREMENTAL)
  ├─ status (SUCCESS/FAILED)
  ├─ cve_count
  ├─ started_at (인덱스)
  ├─ completed_at
  └─ error_message
```

### 4.2 인덱스 전략

**복합 인덱스** (성능 최적화):
```sql
-- 프로젝트별 취약점 조회
CREATE INDEX idx_vuln_project_cve 
  ON vulnerability_results(project_id, cve_id);

-- CVE별 영향 프로젝트 역방향 조회
CREATE INDEX idx_vuln_cve_project 
  ON vulnerability_results(cve_id, project_id);

-- 심각도별 필터링
CREATE INDEX idx_vuln_severity_project 
  ON vulnerability_results(severity, project_id);
```

---

## 5. 서비스 아키텍처

### 5.1 Service A: 형상관리 수집 (service-a-collector, :8001)

**역할 및 책임**:
- GitHub/GitLab 저장소 연동 및 클론
- 의존성 매니페스트 파일 파싱 (requirements.txt, pyproject.toml, package.json, pom.xml, build.gradle 등)
- deps.dev API 호출로 전이 의존성(transitive dependencies) 수집
- 라이브러리 → PURL(Package URL) 변환
- 프로젝트 스냅샷 생성 및 DB 저장

**주요 클래스/함수**:
```
app/
├── api/
│   ├── projects.py        # POST /api/projects, GET /api/projects/{id}
│   └── snapshots.py       # POST /api/projects/{id}/snapshots
├── services/
│   ├── git_service.py     # GitService.clone(url) → repo_path
│   ├── parser_service.py  # ParserService.parse(repo_path) → List[Library]
│   ├── deps_dev_client.py # DepsDevClient.fetch_transitive(purl) → List[Library]
│   └── snapshot_service.py# SnapshotService.create(project_id, commit_hash)
└── parsers/
    ├── pypi_parser.py     # requirements.txt, pyproject.toml
    ├── npm_parser.py      # package.json, package-lock.json
    └── maven_parser.py    # pom.xml
```

**API 엔드포인트**:

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/api/projects` | 프로젝트 등록 |
| GET | `/api/projects` | 프로젝트 목록 |
| GET | `/api/projects/{id}` | 프로젝트 상세 |
| POST | `/api/projects/{id}/snapshots` | 스냅샷 생성 (분석 시작) |
| GET | `/api/projects/{id}/snapshots` | 스냅샷 목록 |
| GET | `/api/projects/{id}/libraries` | 라이브러리 목록 |

**요청/응답 스키마 예시 (POST /api/projects)**:
```json
// Request
{
  "name": "my-app",
  "repo_url": "https://github.com/example/my-app.git",
  "vcs_type": "github",
  "access_token": "ghp_xxx"
}
// Response (201)
{
  "id": 1,
  "name": "my-app",
  "repo_url": "https://github.com/example/my-app.git",
  "created_at": "2026-04-20T09:00:00Z"
}
```

**데이터 흐름**:
```
1. POST /api/projects/{id}/snapshots 수신
2. GitService → 저장소 clone (임시 디렉토리)
3. ParserService → 매니페스트 파일 식별 및 파싱
4. DepsDevClient → 각 직접 의존성에 대해 전이 의존성 조회
5. LibraryService → libraries 테이블 upsert (PURL 기준)
6. project_libraries 테이블에 매핑 저장
7. snapshot.status = 'done'으로 업데이트
```

---

### 5.2 Service B: CVE 수집 (service-b-nvd-sync, :8002)

**역할 및 책임**:
- CVE List V5 (GitHub: CVEProject/cvelistV5) 자동 동기화
- CVE 메타데이터 파싱 (CVSS v3.x, CWE, CPE)
- 증분 동기화 지원 (마지막 동기화 이후 변경분만)
- 동기화 이력 관리

**주요 클래스/함수**:
```
app/
├── api/
│   ├── cves.py            # GET /api/cves, GET /api/cves/{cve_id}
│   └── sync.py            # POST /api/sync/full, POST /api/sync/incremental
├── services/
│   ├── cve_sync_service.py # CveSyncService.sync(mode)
│   ├── cve_parser.py       # CveParser.parse(json_dict) → CveEntry
│   └── github_client.py    # GitHubClient.fetch_cve_list_v5()
└── scheduler.py            # APScheduler: 매일 03:00 KST 동기화
```

**API 엔드포인트**:

| 메서드 | 경로 | 설명 |
|--------|------|------|
| GET | `/api/cves` | CVE 목록 (페이지네이션) |
| GET | `/api/cves/{cve_id}` | CVE 상세 (예: CVE-2024-12345) |
| GET | `/api/cves/search` | 키워드/심각도 검색 |
| POST | `/api/sync/full` | 전체 동기화 트리거 |
| POST | `/api/sync/incremental` | 증분 동기화 트리거 |
| GET | `/api/sync/history` | 동기화 이력 |

**요청/응답 스키마 예시 (GET /api/cves/{cve_id})**:
```json
{
  "cve_id": "CVE-2024-12345",
  "description": "SQL injection in ...",
  "cvss_v3_score": 9.8,
  "cvss_v3_vector": "CVSS:3.1/AV:N/AC:L/...",
  "severity": "CRITICAL",
  "published_date": "2024-06-15T00:00:00Z",
  "cpe_matches": [
    {"cpe_uri": "cpe:2.3:a:vendor:product:1.0:*:*:*:*:*:*:*"}
  ]
}
```

**데이터 흐름**:
```
1. APScheduler 트리거 또는 수동 호출
2. GitHubClient → cvelistV5 저장소 clone/pull
3. CveParser → 각 JSON 파일 파싱
4. cve_entries, cve_cpe_matches 테이블 upsert
5. nvd_sync_history 테이블에 결과 기록
```

---

### 5.3 Service C: 취약점 도출 (service-c-analyzer, :8003)

**역할 및 책임**:
- 프로젝트 라이브러리 × CVE 매핑 수행
- OSV.dev API를 통한 PURL 기반 취약점 매칭 (1차)
- CPE 기반 매칭 (2차, fallback)
- 버전 범위 비교 로직 (semver/PEP 440)
- 취약점 결과 저장 및 상태 관리

**주요 클래스/함수**:
```
app/
├── api/
│   ├── analyze.py         # POST /api/analyze/{project_id}
│   └── vulnerabilities.py # GET /api/vulnerabilities
├── services/
│   ├── analyzer_service.py # AnalyzerService.analyze(project_id)
│   ├── osv_client.py       # OsvClient.query_purl(purl) → List[Vuln]
│   ├── cpe_matcher.py      # CpeMatcher.match(library, cve) → bool
│   └── version_matcher.py  # VersionMatcher.in_range(version, range_spec)
```

**API 엔드포인트**:

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/api/analyze/{project_id}` | 취약점 분석 시작 |
| GET | `/api/vulnerabilities` | 취약점 목록 (필터: project_id, severity, status) |
| GET | `/api/vulnerabilities/{id}` | 취약점 상세 |
| PATCH | `/api/vulnerabilities/{id}/status` | 상태 변경 (scheduled/in_progress/fixed) |

**요청/응답 스키마 예시 (POST /api/analyze/{project_id})**:
```json
// Response (202 Accepted)
{
  "task_id": "uuid-xxx",
  "project_id": 1,
  "status": "in_progress",
  "estimated_seconds": 30
}
```

**데이터 흐름**:
```
1. POST /api/analyze/{project_id} 수신
2. project_libraries 조회 → 라이브러리 목록
3. 각 라이브러리에 대해:
   a. OsvClient.query_purl(purl) → CVE 후보군
   b. VersionMatcher로 버전 범위 검증
   c. (fallback) CpeMatcher로 CPE 기반 재검증
4. vulnerability_results upsert
5. (옵션) Service D에 LLM 조치법 요청
```

---

### 5.4 Service D: LLM Agent (service-d-llm-agent, :8004)

**역할 및 책임**:
- 취약점에 대한 조치법(remediation) 생성
- OpenAI(gpt-4o-mini) / Anthropic(claude-haiku-4-5) 모델 선택 가능
- 프롬프트 템플릿 관리
- API 사용량 추적 및 캐싱

**주요 클래스/함수**:
```
app/
├── api/
│   └── advice.py          # POST /api/advice/generate
├── services/
│   ├── llm_router.py      # LlmRouter.generate(vuln, model)
│   ├── openai_client.py   # OpenAiClient.chat(prompt)
│   ├── anthropic_client.py# AnthropicClient.chat(prompt)
│   └── prompt_builder.py  # PromptBuilder.build(vulnerability) → str
└── templates/
    └── remediation_prompt.txt
```

**API 엔드포인트**:

| 메서드 | 경로 | 설명 |
|--------|------|------|
| POST | `/api/advice/generate` | 단일 취약점 조치법 생성 |
| POST | `/api/advice/batch` | 여러 취약점 일괄 처리 |
| GET | `/api/advice/{vuln_id}` | 기존 조치법 조회 |

**요청/응답 스키마 예시**:
```json
// POST /api/advice/generate
// Request
{
  "vulnerability_id": 123,
  "model": "claude-haiku-4-5"
}
// Response (200)
{
  "advice_id": 456,
  "vulnerability_id": 123,
  "advice_content": "## 조치 방법\n1. 버전 X로 업그레이드...",
  "llm_model": "claude-haiku-4-5",
  "generated_at": "2026-04-20T10:00:00Z"
}
```

**데이터 흐름**:
```
1. POST /api/advice/generate 수신
2. vulnerability_results, libraries, cve_entries 조회로 컨텍스트 수집
3. PromptBuilder → 시스템/사용자 프롬프트 작성
4. LlmRouter → 선택된 LLM 호출
5. vulnerability_llm_advice 테이블에 저장
```

---

### 5.5 Service E: 관리자 UI (service-e-admin, :8080)

**역할 및 책임**:
- 관리자 화면 제공 (FastAPI + Jinja2 SSR)
- 사용자 인증/인가 (JWT, 역할 기반)
- Service A/B/C/D를 호출하여 데이터 통합 표시
- 대시보드, 프로젝트 관리, 취약점 관리, CVE 조회 화면 제공

**주요 클래스/함수**:
```
backend/
├── app/
│   ├── routers/
│   │   ├── auth.py        # 로그인/로그아웃
│   │   ├── dashboard.py   # 대시보드
│   │   ├── projects.py    # 프로젝트 CRUD
│   │   ├── vulnerabilities.py
│   │   └── users.py       # 사용자 관리 (ADMIN만)
│   ├── middleware/
│   │   ├── auth_middleware.py # JWT 검증
│   │   └── audit_middleware.py# 감사 로그
│   └── clients/
│       ├── service_a_client.py
│       ├── service_b_client.py
│       ├── service_c_client.py
│       └── service_d_client.py
frontend/
└── templates/             # Jinja2 + AdminLTE 3.x
```

**API 엔드포인트 (Web UI 라우트)**:

| 메서드 | 경로 | 설명 | 권한 |
|--------|------|------|------|
| GET | `/login` | 로그인 페이지 | 누구나 |
| POST | `/login` | 로그인 처리 | 누구나 |
| GET | `/dashboard` | 대시보드 | 로그인 |
| GET | `/projects` | 프로젝트 목록 | 로그인 |
| GET | `/projects/{id}` | 프로젝트 상세 | 로그인 |
| GET | `/vulnerabilities` | 취약점 목록 | 로그인 |
| GET | `/cves` | CVE 조회 | 로그인 |
| GET | `/admin/users` | 사용자 관리 | ADMIN |

**데이터 흐름**:
```
사용자 브라우저
   │
   ▼ HTTP Request
[Auth Middleware] → JWT 검증
   │
   ▼
[Router] → 비즈니스 로직
   │
   ├─→ ServiceXClient → 다른 서비스 호출
   │
   ▼
[Jinja2 Template Rendering] → HTML 응답
```

---

## 6. API 설계

### 6.1 공통 설계 원칙

- **REST 규약 준수**: 자원 중심 URI, HTTP 메서드 의미 일치
- **JSON 직렬화**: 모든 요청/응답은 `application/json` (Service E의 SSR 페이지 제외)
- **버전 관리**: `/api/v1/...` 형태(현 단계는 `/api/...` 단일 버전)
- **페이지네이션**: `?page=1&size=20` (offset-based, 추후 cursor-based 검토)
- **정렬/필터**: `?sort=created_at:desc&severity=CRITICAL`

### 6.2 인증/인가 요구사항

**인증 방식**:
- **Service E (UI)**: JWT 쿠키 기반 (HttpOnly, Secure, SameSite=Lax)
- **Service A/B/C/D (Backend API)**: 
  - 내부 호출: 서비스 간 공유 시크릿(`X-Internal-Token` 헤더)
  - 외부 호출: API Key (`X-API-Key` 헤더)

**권한 모델 (RBAC)**:

| 역할 | 권한 |
|------|------|
| **AP** (Application) | 자기 프로젝트 조회, 취약점 조회 |
| **GOVERNANCE** | 모든 프로젝트/취약점 조회, 상태 변경, CVE 관리자 노트 작성 |
| **ADMIN** | 사용자 관리, 시스템 설정, 모든 권한 |

**JWT 페이로드**:
```json
{
  "sub": "user_id",
  "email": "user@example.com",
  "role": "GOVERNANCE",
  "exp": 1735689600,
  "iat": 1735603200
}
```

### 6.3 표준 에러 응답 포맷

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "프로젝트 이름은 필수입니다",
    "details": [
      {"field": "name", "issue": "missing"}
    ],
    "request_id": "uuid-xxx",
    "timestamp": "2026-04-20T10:00:00Z"
  }
}
```

### 6.4 에러 코드 표준

| HTTP | 에러 코드 | 의미 |
|------|----------|------|
| 400 | `VALIDATION_ERROR` | 요청 검증 실패 |
| 401 | `UNAUTHORIZED` | 인증 누락/만료 |
| 403 | `FORBIDDEN` | 권한 부족 |
| 404 | `NOT_FOUND` | 리소스 없음 |
| 409 | `CONFLICT` | 중복/상태 충돌 |
| 422 | `UNPROCESSABLE_ENTITY` | Pydantic 검증 실패 |
| 429 | `RATE_LIMIT_EXCEEDED` | 외부 API rate limit |
| 500 | `INTERNAL_ERROR` | 서버 오류 |
| 502 | `UPSTREAM_ERROR` | 외부 서비스(GitHub/OSV/LLM) 실패 |
| 503 | `SERVICE_UNAVAILABLE` | DB 연결 실패 등 |

---

## 7. Atomic Unit 정의

총 36개 Atomic Unit, 5개 Phase로 구분.
각 Unit의 완료 기준: (1) 단위 테스트 통과, (2) 코드 리뷰 승인, (3) 통합 테스트 시나리오 1건 이상 추가.

### Phase 1: 공통 인프라 (AU-01 ~ AU-06)

| ID | Atomic Unit | 완료 기준 |
|----|-------------|----------|
| AU-01 | `common/database.py` SQLAlchemy 엔진/세션 팩토리 | `get_db()` 의존성 주입 작동 |
| AU-02 | `common/models/` 모든 ORM 모델 정의 | `create_all()` 시 모든 테이블 생성 |
| AU-03 | `common/schemas/` Pydantic v2 스키마 정의 | 모든 요청/응답 모델 검증 통과 |
| AU-04 | `common/config.py` Pydantic Settings 환경변수 로딩 | `.env` 기반 설정 정상 로딩 |
| AU-05 | `common/utils/logger.py` 구조화 로깅 (JSON) | 모든 서비스에서 동일 포맷 출력 |
| AU-06 | Alembic 초기 마이그레이션 작성 | `alembic upgrade head` 성공 |

### Phase 2: Service A (AU-07 ~ AU-13)

| ID | Atomic Unit | 완료 기준 |
|----|-------------|----------|
| AU-07 | GitService 저장소 clone | 임시 디렉토리에 clone 성공 |
| AU-08 | PypiParser (requirements.txt, pyproject.toml) | 샘플 파일 파싱 단위 테스트 |
| AU-09 | NpmParser (package.json, lock 파일) | 샘플 파일 파싱 단위 테스트 |
| AU-10 | MavenParser (pom.xml) | 샘플 파일 파싱 단위 테스트 |
| AU-11 | DepsDevClient 전이 의존성 수집 | mock 응답 기반 단위 테스트 |
| AU-12 | SnapshotService 통합 흐름 | E2E: 저장소 등록→스냅샷 생성 성공 |
| AU-13 | Service A REST API 엔드포인트 | OpenAPI 문서 자동 생성 |

### Phase 3: Service B (AU-14 ~ AU-19)

| ID | Atomic Unit | 완료 기준 |
|----|-------------|----------|
| AU-14 | GitHubClient cvelistV5 동기화 | 1개 CVE JSON 다운로드 성공 |
| AU-15 | CveParser CVSS v3.x 파싱 | 다양한 vector 문자열 파싱 |
| AU-16 | CveParser CPE Match 추출 | configurations 노드 파싱 |
| AU-17 | CveSyncService 전체/증분 동기화 | 전체 모드 1회, 증분 모드 1회 작동 |
| AU-18 | APScheduler 03:00 KST 일일 동기화 | 시뮬레이션 트리거 성공 |
| AU-19 | Service B REST API 엔드포인트 | 검색/상세 조회 정상 |

### Phase 4: Service C (AU-20 ~ AU-25)

| ID | Atomic Unit | 완료 기준 |
|----|-------------|----------|
| AU-20 | OsvClient PURL 기반 조회 | OSV.dev mock 응답 기반 테스트 |
| AU-21 | VersionMatcher (PEP 440, semver) | 경계값 단위 테스트 ≥ 20건 |
| AU-22 | CpeMatcher fallback 매칭 | 일치/불일치 케이스 테스트 |
| AU-23 | AnalyzerService 통합 분석 흐름 | 샘플 프로젝트 1건 분석 완료 |
| AU-24 | 취약점 상태 전이 로직 | detected→scheduled→in_progress→fixed |
| AU-25 | Service C REST API 엔드포인트 | 분석 트리거 + 결과 조회 정상 |

### Phase 5: Service D + E (AU-26 ~ AU-36)

| ID | Atomic Unit | 완료 기준 |
|----|-------------|----------|
| AU-26 | PromptBuilder 템플릿 적용 | 변수 치환 검증 |
| AU-27 | OpenAiClient 호출 + 토큰 카운팅 | mock 호출 단위 테스트 |
| AU-28 | AnthropicClient 호출 + 토큰 카운팅 | mock 호출 단위 테스트 |
| AU-29 | LlmRouter 모델 선택/폴백 | 모델 미가용 시 폴백 검증 |
| AU-30 | Service D REST API + 캐싱 | 동일 입력 재호출 시 캐시 히트 |
| AU-31 | Service E 인증 (JWT 발급/검증) | 로그인→대시보드 접근 시나리오 |
| AU-32 | Service E RBAC 미들웨어 | 권한별 페이지 접근 검증 |
| AU-33 | Service E 대시보드/프로젝트 페이지 | 통계 카드, 차트 정상 표시 |
| AU-34 | Service E 취약점/CVE 페이지 | 필터/페이지네이션 작동 |
| AU-35 | Service E 사용자 관리 + 감사 로그 | 모든 변경 audit_logs 기록 |
| AU-36 | docker-compose 통합 + 헬스체크 | `docker compose up` 시 모두 healthy |

---

## 8. 구현 가이드라인

### 8.1 SOLID 원칙 적용

- **S (Single Responsibility)**: 1 클래스 = 1 책임. Service 계층은 비즈니스 로직만, Repository 계층은 DB 접근만.
- **O (Open/Closed)**: 새 파서(Go, Rust 등) 추가 시 `BaseParser` 상속만으로 확장 가능.
- **L (Liskov)**: `BaseParser`의 모든 서브클래스는 `parse(path) → List[Library]` 시그니처 보장.
- **I (Interface Segregation)**: LLM 클라이언트는 `ChatClient` 인터페이스만 노출 (사용량 추적은 별도 Mixin).
- **D (Dependency Inversion)**: FastAPI `Depends`로 Repository/Service 주입. 직접 `import` 후 인스턴스화 금지.

### 8.2 에러 처리 표준

```python
# 1. 도메인 예외 정의 (common/exceptions.py)
class DomainError(Exception):
    code: str
    http_status: int

class ValidationError(DomainError):
    code = "VALIDATION_ERROR"
    http_status = 400

class UpstreamError(DomainError):
    code = "UPSTREAM_ERROR"
    http_status = 502

# 2. 글로벌 핸들러 (FastAPI exception_handler)
@app.exception_handler(DomainError)
async def domain_exc_handler(request, exc):
    return JSONResponse(
        status_code=exc.http_status,
        content={"error": {"code": exc.code, "message": str(exc), ...}}
    )
```

**원칙**:
- 외부 API 호출은 반드시 `try/except` 후 `UpstreamError`로 변환
- 검증 오류는 Pydantic이 자동 처리 (422), 도메인 검증은 명시적 raise
- 비즈니스 로직 내부에서 HTTP 상태 코드를 다루지 않음

### 8.3 로깅 표준

**구조화 로깅 (JSON 포맷)**:
```json
{
  "timestamp": "2026-04-20T10:00:00.123Z",
  "level": "INFO",
  "service": "service-a-collector",
  "request_id": "uuid-xxx",
  "user_id": 42,
  "event": "project.created",
  "project_id": 1,
  "duration_ms": 152
}
```

**로깅 규칙**:
- `request_id`: 모든 요청에 UUID 부여, 미들웨어에서 주입
- 외부 API 호출은 `event: "external.<service>.<action>"`, `duration_ms` 필수
- 민감정보(access_token, password, API key) **로깅 금지** (마스킹 유틸 사용)
- `ERROR` 레벨에는 stack trace 포함 (`exc_info=True`)

### 8.4 코드 품질

- **포맷터**: `ruff format` (line-length=100)
- **린터**: `ruff check` + `mypy --strict`
- **테스트**: `pytest` + `pytest-asyncio` + `pytest-cov` (≥80%)
- **커밋**: Conventional Commits (`feat:`, `fix:`, `refactor:` ...)

---

## 9. 비기능 요구사항

### 9.1 성능 SLA

| 지표 | 목표 | 측정 방법 |
|------|------|----------|
| API 응답 (p95, 조회) | < 300ms | 로드 테스트 (Locust) |
| API 응답 (p99, 조회) | < 800ms | 로드 테스트 |
| 프로젝트 분석(라이브러리 100개) | < 60초 | E2E 측정 |
| CVE 전체 동기화 | < 30분 | nvd_sync_history 측정 |
| LLM 조치법 생성 (1건) | < 10초 | API 응답 측정 |
| 동시 분석 작업 | ≥ 5건 | APScheduler 동시성 |

[미검증] 위 수치는 목표치이며, 실제 환경에서 부하 테스트 후 조정 필요.

### 9.2 보안 요구사항

- **전송 구간 암호화**: 모든 외부 통신 HTTPS (TLS 1.2+). 내부 통신은 Docker 네트워크 격리.
- **저장 데이터 암호화**: GitHub/GitLab access_token은 `cryptography.fernet`으로 암호화 후 저장.
- **인증**: JWT 만료 시간 1시간, refresh token 7일.
- **인가**: 모든 보호 엔드포인트에 RBAC 데코레이터 적용. 단위 테스트로 권한별 검증.
- **입력 검증**: Pydantic으로 모든 요청 검증. SQL Injection 방어는 SQLAlchemy ORM 사용으로 해결.
- **시크릿 관리**: 환경변수 또는 Docker Secrets (`.env`는 git ignore).
- **감사 로그**: 모든 CREATE/UPDATE/DELETE 작업은 `audit_logs` 테이블에 기록.
- **취약점 스캔**: `pip-audit`, `safety`로 정기 의존성 스캔 (CI에 통합).
- **OWASP Top 10 대응**:
  - A01 Broken Access Control → RBAC 미들웨어
  - A02 Cryptographic Failures → fernet 암호화
  - A03 Injection → ORM, Pydantic 검증
  - A07 Identification and Authentication Failures → bcrypt 해싱(work factor=12), 로그인 실패 5회 잠금

### 9.3 확장성 목표

| 차원 | 초기 목표 | 1년 후 목표 |
|------|----------|------------|
| 등록 프로젝트 수 | 50 | 500 |
| 라이브러리 수 (마스터) | 50,000 | 500,000 |
| CVE 엔트리 수 | 250,000 | 350,000+ |
| 일일 분석 작업 수 | 100 | 5,000 |
| 동시 사용자 (UI) | 20 | 200 |

**확장 전략**:
- **DB 확장**: 개발은 SQLite, 프로덕션은 PostgreSQL 15+. Read replica 도입 (Service E 조회 분산).
- **Service 확장**: Service A/C는 stateless → 수평 확장 가능. Uvicorn worker 수 조정.
- **캐시**: Redis 도입(2단계). LLM 응답, OSV 응답 캐싱.
- **큐**: 분석 작업 폭증 시 Celery + Redis broker로 비동기화(2단계).

[미검증] 1년 후 목표 수치는 사용자 채택 추정치이며, 실 운영 통계로 조정 필요.

### 9.4 가용성 / 운영

- **헬스체크**: 모든 서비스 `GET /health` 엔드포인트 제공. docker-compose `healthcheck` 설정.
- **graceful shutdown**: SIGTERM 수신 시 진행 중 요청 완료 후 종료(Uvicorn 기본 동작).
- **백업**: PostgreSQL 일일 덤프(`pg_dump`), 7일 보관.
- **모니터링**: [미검증] Prometheus + Grafana 도입은 2단계 검토.

### 9.5 호환성

- **OS**: Linux (Docker 호스트), 개발은 macOS/Windows 지원.
- **Python**: 3.12 이상 (3.13 호환 검증 [미검증]).
- **브라우저 (Service E)**: Chrome 120+, Firefox 120+, Safari 17+, Edge 120+.

---

## 부록 A: 참조 공식 문서

| 라이브러리/표준 | 공식 문서 |
|----------------|----------|
| FastAPI 0.115 | https://fastapi.tiangolo.com/ |
| SQLAlchemy 2.0 | https://docs.sqlalchemy.org/en/20/ |
| Pydantic 2.10 | https://docs.pydantic.dev/2.10/ |
| Alembic 1.14 | https://alembic.sqlalchemy.org/ |
| httpx 0.28 | https://www.python-httpx.org/ |
| APScheduler 3.10 | https://apscheduler.readthedocs.io/en/3.x/ |
| OpenAI Python SDK | https://github.com/openai/openai-python |
| Anthropic Python SDK | https://docs.anthropic.com/en/api/client-sdks |
| OSV.dev API | https://google.github.io/osv.dev/api/ |
| deps.dev API | https://docs.deps.dev/api/v3/ |
| CVE List V5 | https://github.com/CVEProject/cvelistV5 |
| Package URL (PURL) spec | https://github.com/package-url/purl-spec |
| CVSS v3.1 | https://www.first.org/cvss/v3-1/ |
| OWASP Top 10 (2021) | https://owasp.org/Top10/ |

---

**문서 종료**  
**작성**: Claude (Architect, Opus 4.6)  
**최종 업데이트**: 2026-04-20
