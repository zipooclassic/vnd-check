# MSA 소스코드 취약점 분석 시스템 - 개발계획서

> 작성일: 2026-02-23  
> 버전: v2.0  
> 아키텍처 패턴: Domain-Driven Design (DDD)  
> 인증/인가: Microsoft Entra ID (Azure AD)

---

## 1. 프로젝트 개요

### 1.1 목적

소프트웨어 프로젝트의 형상관리 저장소(GitHub/GitLab)에서 사용 중인 라이브러리를 자동 수집하고, 복수의 취약점 데이터 소스(CVE List V5, NVD, OSV.dev)와 매핑하여 취약점을 도출·관리하는 MSA 기반 자동화 시스템 구축.

### 1.2 핵심 개선 방향 (v1.0 → v2.0)

| 구분 | v1.0 | v2.0 |
|------|------|------|
| CVE 수집 | NVD API 단일 소스 | CVE List V5 + NVD + OSV.dev 삼중 소스 |
| 초기 수집 속도 | 수십 시간 (NVD API rate limit) | 수십 분 (GitHub clone bulk) |
| 패키지 매핑 | CPE 기반 (오탐 다수) | OSV.dev PURL 기반 (고정확도) |
| 인증/인가 | JWT 자체 구현 | Microsoft Entra ID (OAuth 2.0 / OIDC) |
| 아키텍처 | 레이어드 아키텍처 | DDD (Domain-Driven Design) |

---

## 2. 아키텍처 설계

### 2.1 DDD 계층 구조

```
┌─────────────────────────────────────────────────────────┐
│                  Presentation Layer                      │
│         (FastAPI Controllers / React UI)                 │
│         - Entra ID 토큰 검증 (MSAL)                      │
├─────────────────────────────────────────────────────────┤
│                  Application Layer                       │
│         (Use Cases / Application Services)              │
│         - Command / Query 핸들러 (CQRS)                 │
│         - 도메인 이벤트 발행                              │
├─────────────────────────────────────────────────────────┤
│                   Domain Layer                           │
│         (Entities / Value Objects / Aggregates)         │
│         - 도메인 모델 / 비즈니스 규칙                     │
│         - Domain Services / Domain Events                │
├─────────────────────────────────────────────────────────┤
│                Infrastructure Layer                      │
│         (Repository 구현 / External API 클라이언트)      │
│         - SQLAlchemy ORM / DB 접근                       │
│         - CVE List V5 / NVD / OSV.dev 클라이언트         │
└─────────────────────────────────────────────────────────┘
```

### 2.2 Bounded Context 정의

```
┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
│  Repository BC   │  │  Vulnerability BC │  │   Advisory BC    │
│  (형상관리 수집)  │  │  (취약점 도출)    │  │  (취약점 DB 관리) │
│                  │  │                  │  │                  │
│ - Project        │  │ - VulnResult     │  │ - CVEEntry       │
│ - Repository     │  │ - VulnAction     │  │ - CPEMatch       │
│ - Snapshot       │  │ - LLMAdvice      │  │ - AdminNote      │
│ - Library        │  │ - AdminNote      │  │ - SyncHistory    │
└────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘
         │                     │                      │
         └─────────────────────┴──────────────────────┘
                         Shared Kernel
                    (공통 Value Objects, ID 타입)
```

### 2.3 도메인 모델 핵심 설계

#### Repository Bounded Context

```python
# Aggregate Root
class Project:
    project_id: ProjectId          # Value Object
    name: str
    repositories: list[Repository]
    snapshots: list[Snapshot]
    
    def register_repository(self, url: RepositoryUrl, token: AccessToken) -> Repository: ...
    def take_snapshot(self, commit: CommitHash) -> Snapshot: ...
    def trigger_analysis(self) -> DomainEvent: ...

# Entity
class Repository:
    repository_id: RepositoryId
    project_id: ProjectId
    platform: RepositoryPlatform   # Enum: GITHUB / GITLAB
    url: RepositoryUrl             # Value Object (URL 유효성 검증)
    branch: BranchName
    webhook_secret: WebhookSecret

# Value Objects
class Library:
    name: str
    version: SemanticVersion       # semver 파싱/비교 포함
    ecosystem: Ecosystem           # Enum: PYPI/NPM/MAVEN/GRADLE/GO/GEM/NUGET
    purl: PackageURL               # pkg:ecosystem/name@version
    cpe_uri: Optional[CPEUri]
    is_direct: bool
    hash_key: SHA256Hash
```

#### Advisory Bounded Context

```python
# Aggregate Root
class CVEEntry:
    cve_id: CVEId                  # Value Object (CVE-YYYY-NNNNN 형식 검증)
    description: str
    cvss_v3: Optional[CVSSScore]   # Value Object (0.0 ~ 10.0 범위 검증)
    cvss_v4: Optional[CVSSScore]
    severity: Severity             # Enum: CRITICAL/HIGH/MEDIUM/LOW/NONE
    cpe_matches: list[CPEMatch]
    osv_aliases: list[OSVId]       # GHSA-xxxx, PYSEC-xxxx 등
    
    def is_affecting(self, library: Library) -> bool: ...
    def get_affected_version_range(self, ecosystem: Ecosystem) -> VersionRange: ...

# Value Objects
class CVSSScore:
    score: Decimal                 # 0.0 ~ 10.0
    vector: str
    
    @property
    def severity(self) -> Severity: ...

class VersionRange:
    introduced: Optional[SemanticVersion]
    fixed: Optional[SemanticVersion]
    
    def contains(self, version: SemanticVersion) -> bool: ...
```

#### Vulnerability Bounded Context

```python
# Aggregate Root
class VulnerabilityResult:
    vuln_id: VulnId
    project_id: ProjectId
    library: LibrarySnapshot       # Library 스냅샷 (불변)
    cve_id: CVEId
    detected_at: datetime
    status: VulnStatus             # Enum: DETECTED/SCHEDULED/IN_PROGRESS/RESOLVED
    assignee: Optional[UserId]
    scheduled_date: Optional[date]
    llm_advice: Optional[LLMAdvice]
    admin_notes: list[AdminNote]
    
    def assign(self, user_id: UserId) -> None: ...
    def schedule(self, date: date) -> None: ...
    def resolve(self, note: str) -> VulnResolvedEvent: ...
    def request_llm_advice(self) -> LLMAdviceRequestedEvent: ...
```

---

## 3. 시스템 아키텍처

### 3.1 전체 구성도

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Docker Compose Network                          │
│                                                                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────┐ │
│  │  Service A   │  │  Service B   │  │  Service C   │  │ Service D  │ │
│  │  형상관리    │  │  취약점 DB   │  │  취약점 도출  │  │ LLM Agent  │ │
│  │  수집 서비스  │  │  수집 서비스  │  │  서비스      │  │  서비스    │ │
│  │  :8001       │  │  :8002       │  │  :8003       │  │  :8004     │ │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └─────┬──────┘ │
│         │                  │                  │                │        │
│         └──────────────────┴──────────┬───────┘                │        │
│                                       │                         │        │
│                          ┌────────────▼────────────┐            │        │
│                          │      PostgreSQL DB       │            │        │
│                          │  (SQLite → PG 전환 가능) │            │        │
│                          └─────────────────────────┘            │        │
│                                                                  │        │
│  ┌───────────────────────────────────────────────────────────────┘        │
│  │  Service E - 관리자 UI  (:8080 API / :3000 Frontend)                   │
│  │  Entra ID MSAL 인증 → Role 기반 접근 제어                               │
│  └────────────────────────────────────────────────────────────────────── │
└─────────────────────────────────────────────────────────────────────────┘

외부 연동:
  GitHub / GitLab API        → Service A
  CVE List V5 (GitHub)       → Service B (초기 bulk)
  NVD API                    → Service B (증분/CVSS 보강)
  OSV.dev API                → Service B + Service C (패키지 매핑)
  OpenAI / Claude API        → Service D
  Microsoft Entra ID         → Service E (인증/인가)
```

### 3.2 CVE 수집 최적화 전략

```
[초기 전체 수집 - 수십 분]
CVE List V5 (GitHub)
└─ git clone / pull → JSON bulk parse → DB insert
   └─ 약 25만+ CVE, 수십 분 완료 (NVD API 대비 100배+ 빠름)

[CVSS 보강 - 병렬 처리]
NVD API (증분)
└─ CVE ID 기준 CVSS Score, Vector 보강
   └─ API Key 사용 시 0.6초/req → 청크 단위 처리

[패키지-CVE 매핑 - OSV querybatch]
OSV.dev API
└─ POST /v1/querybatch (최대 1000건 동시)
   └─ PURL 기반 정확한 버전 범위 매핑
   └─ Rate Limit 없음

[일별 증분]
CVE List V5 daily delta release → NVD API lastModified 보강 → OSV 재매핑
```

### 3.3 서비스별 DDD 적용

| 서비스 | Bounded Context | Aggregate Root | Domain Events |
|--------|----------------|----------------|---------------|
| Service A | Repository BC | Project | SnapshotCreated, LibraryCollected |
| Service B | Advisory BC | CVEEntry | CVESynced, CVSSUpdated |
| Service C | Vulnerability BC | VulnerabilityResult | VulnDetected, VulnResolved |
| Service D | LLM BC | LLMAdvice | AdviceGenerated |
| Service E | Identity BC | User | UserLoggedIn, RoleAssigned |

---

## 4. 인증/인가 설계 (Microsoft Entra ID)

### 4.1 개요

Microsoft Entra ID(구 Azure Active Directory)를 IdP로 사용하여 OAuth 2.0 Authorization Code Flow + PKCE 방식으로 인증을 처리합니다.

### 4.2 인증 흐름

```
[Frontend (React)]
    │
    ├─ 1. MSAL.js로 Entra ID 로그인 요청
    │       └─ Authorization Code + PKCE
    │
    ├─ 2. Entra ID 인증 완료
    │       └─ Access Token (JWT) + ID Token 반환
    │
    ├─ 3. API 호출 시 Authorization: Bearer {access_token}
    │
[Backend (FastAPI)]
    │
    ├─ 4. 토큰 검증
    │       └─ MSAL Python으로 서명 검증
    │       └─ Audience, Issuer, Expiry 검증
    │
    └─ 5. Role 기반 접근 제어 (RBAC)
            └─ Entra ID App Role → FastAPI Dependency

[Entra ID]
    ├─ App Registration (Service E Frontend + Backend)
    ├─ App Roles 정의
    └─ 사용자/그룹 역할 할당
```

### 4.3 App Roles 정의

| Role ID | Role 이름 | 설명 | 접근 범위 |
|---------|-----------|------|----------|
| `VndSystem.Admin` | 시스템 관리자 | 전체 기능 접근 | 모든 API |
| `VndSystem.SecurityAnalyst` | 보안 담당자 | 취약점 조회/관리 | 취약점, CVE, 대시보드 |
| `VndSystem.Developer` | 개발 담당자 | 자신의 프로젝트만 조회 | 프로젝트별 필터링 |
| `VndSystem.Viewer` | 읽기 전용 | 조회만 가능 | GET API 전체 |

### 4.4 Entra ID 설정 구성

```
Azure App Registration 구성:
  ├─ Application Name: VND-Check System
  ├─ Supported Account Types: 조직 계정 전용
  ├─ Redirect URI: http://localhost:3000/auth/callback (개발)
  │                https://vnd.company.com/auth/callback (운영)
  │
  ├─ API Permissions:
  │   └─ Microsoft Graph: User.Read (기본 프로필)
  │
  ├─ App Roles (Backend API):
  │   ├─ VndSystem.Admin
  │   ├─ VndSystem.SecurityAnalyst
  │   ├─ VndSystem.Developer
  │   └─ VndSystem.Viewer
  │
  └─ Expose an API:
      └─ Application ID URI: api://{client-id}
```

### 4.5 Backend 토큰 검증 구현

```python
# infrastructure/auth/entra_id.py
from msal import ConfidentialClientApplication
from fastapi import Depends, HTTPException, Security
from fastapi.security import HTTPBearer

class EntraIDTokenValidator:
    """Microsoft Entra ID JWT 토큰 검증"""
    
    def __init__(self, tenant_id: str, client_id: str):
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.jwks_uri = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
    
    async def validate_token(self, token: str) -> TokenClaims:
        """Access Token 서명 검증 및 Claims 추출"""
        # JWKS 기반 서명 검증
        # aud, iss, exp 검증
        # roles claim 추출
        ...

# application/dependencies.py
security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(security),
    validator: EntraIDTokenValidator = Depends(get_validator)
) -> CurrentUser:
    claims = await validator.validate_token(credentials.credentials)
    return CurrentUser(
        user_id=claims["oid"],
        email=claims["upn"],
        roles=claims.get("roles", [])
    )

def require_role(*roles: str):
    """Role 기반 접근 제어 데코레이터"""
    async def _check(user: CurrentUser = Depends(get_current_user)):
        if not any(role in user.roles for role in roles):
            raise HTTPException(status_code=403, detail="권한이 없습니다")
        return user
    return _check

# 사용 예시
@router.delete("/api/v1/projects/{id}")
async def delete_project(
    id: int,
    user: CurrentUser = Depends(require_role("VndSystem.Admin"))
):
    ...
```

### 4.6 Frontend MSAL 설정

```typescript
// src/auth/msalConfig.ts
import { Configuration, PublicClientApplication } from "@azure/msal-browser";

export const msalConfig: Configuration = {
  auth: {
    clientId: import.meta.env.VITE_ENTRA_CLIENT_ID,
    authority: `https://login.microsoftonline.com/${import.meta.env.VITE_ENTRA_TENANT_ID}`,
    redirectUri: import.meta.env.VITE_REDIRECT_URI,
  },
  cache: {
    cacheLocation: "sessionStorage",
    storeAuthStateInCookie: false,
  },
};

export const loginRequest = {
  scopes: [`api://${import.meta.env.VITE_ENTRA_CLIENT_ID}/access_as_user`],
};

export const msalInstance = new PublicClientApplication(msalConfig);
```

### 4.7 환경변수 구성 (.env)

```bash
# Entra ID 설정
ENTRA_TENANT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
ENTRA_CLIENT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
ENTRA_CLIENT_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxx
ENTRA_AUTHORITY=https://login.microsoftonline.com/{tenant_id}

# Frontend
VITE_ENTRA_TENANT_ID=${ENTRA_TENANT_ID}
VITE_ENTRA_CLIENT_ID=${ENTRA_CLIENT_ID}
VITE_REDIRECT_URI=http://localhost:3000/auth/callback
```

---

## 5. 데이터 소스 전략

### 5.1 삼중 소스 구성

```
소스 1: CVE List V5 (MITRE GitHub) - 메인 수집
  URL: https://github.com/CVEProject/cvelistV5
  방식: git clone → JSON bulk parse
  용도: CVE 메타데이터 (ID, 설명, CWE, 공개일)
  속도: 초기 수분 완료 (Rate Limit 없음)
  갱신: daily delta release 파일

소스 2: NVD API v2.0 - CVSS 보강
  URL: https://services.nvd.nist.gov/rest/json/cves/2.0
  방식: CVE ID 기준 증분 조회
  용도: CVSS v3.1/v4.0 Score, Vector, CPE 정보
  속도: API Key 시 0.6초/req
  갱신: 매일 새벽 2시 증분 (lastModified 기준)

소스 3: OSV.dev API - 패키지 매핑 (핵심)
  URL: https://api.osv.dev/v1/querybatch
  방식: PURL 기반 1000건 배치 조회
  용도: 패키지-CVE 매핑, 영향 버전 범위
  속도: Rate Limit 없음
  갱신: 취약점 도출 분석 시 실시간 조회
```

### 5.2 ecosystem → OSV system 매핑

| 내부 ecosystem | OSV ecosystem | PURL type | deps.dev system |
|---------------|--------------|-----------|----------------|
| `pypi` | `PyPI` | `pkg:pypi/` | `PYPI` |
| `npm` | `npm` | `pkg:npm/` | `NPM` |
| `maven` | `Maven` | `pkg:maven/` | `MAVEN` |
| `gradle` | `Maven` | `pkg:maven/` | `MAVEN` |
| `go` | `Go` | `pkg:golang/` | `GO` |
| `gem` | `RubyGems` | `pkg:gem/` | `RUBYGEMS` |
| `nuget` | `NuGet` | `pkg:nuget/` | `NUGET` |

### 5.3 매핑 흐름 (Service C)

```python
# 취약점 도출 핵심 흐름
async def analyze_vulnerabilities(project_id: ProjectId) -> list[VulnerabilityResult]:
    
    # 1. 라이브러리 목록 조회 (PURL 포함)
    libraries = await library_repo.find_by_project(project_id)
    
    # 2. OSV querybatch - 1차 매핑 (정확도 높음)
    osv_results = await osv_client.query_batch([
        {"package": {"name": lib.name, "ecosystem": lib.ecosystem.to_osv()},
         "version": lib.version}
        for lib in libraries
    ])
    
    # 3. NVD CPE - 2차 매핑 (보완/fallback)
    nvd_results = await nvd_mapper.map_by_cpe(
        libraries=[lib for lib in libraries if not osv_results.get(lib.purl)]
    )
    
    # 4. CVE ID 기준 통합 (OSV + NVD JOIN)
    cve_ids = set(osv_results.all_cve_ids()) | set(nvd_results.all_cve_ids())
    cve_details = await cve_repo.find_by_ids(cve_ids)  # CVSS Score 등 포함
    
    # 5. 취약점 결과 생성 및 저장
    return await vuln_service.create_results(libraries, osv_results, cve_details)
```

---

## 6. 디렉토리 구조 (DDD 기반)

```
vnd-check/
├── docs/
│   ├── architecture.md
│   ├── requirements.md
│   └── dev-plan.md (본 문서)
│
├── common/                              # 공유 커널 (Shared Kernel)
│   ├── domain/
│   │   ├── value_objects/
│   │   │   ├── identifiers.py           # ProjectId, CVEId, VulnId 등
│   │   │   ├── package_url.py           # PackageURL Value Object
│   │   │   ├── semantic_version.py      # SemanticVersion (semver 파싱)
│   │   │   ├── cvss_score.py            # CVSSScore Value Object
│   │   │   └── ecosystem.py             # Ecosystem Enum + OSV 매핑
│   │   └── events/
│   │       └── base_event.py            # DomainEvent 기본 클래스
│   └── infrastructure/
│       ├── database.py                  # SQLAlchemy 설정
│       └── event_bus.py                 # 내부 이벤트 버스
│
├── service-a-collector/                 # Repository BC
│   └── app/
│       ├── domain/
│       │   ├── entities/
│       │   │   ├── project.py           # Project Aggregate Root
│       │   │   ├── repository.py        # Repository Entity
│       │   │   └── snapshot.py          # Snapshot Entity
│       │   ├── value_objects/
│       │   │   ├── repository_url.py
│       │   │   ├── commit_hash.py
│       │   │   └── webhook_secret.py
│       │   ├── repositories/            # Repository 인터페이스 (추상)
│       │   │   ├── i_project_repo.py
│       │   │   └── i_library_repo.py
│       │   └── events/
│       │       ├── snapshot_created.py
│       │       └── library_collected.py
│       ├── application/
│       │   ├── commands/
│       │   │   ├── register_project.py  # Command
│       │   │   └── trigger_analysis.py  # Command
│       │   ├── queries/
│       │   │   ├── get_project.py       # Query
│       │   │   └── list_libraries.py    # Query
│       │   └── services/
│       │       └── collector_service.py # Application Service
│       └── infrastructure/
│           ├── repositories/            # Repository 구현체
│           │   ├── sqlalchemy_project_repo.py
│           │   └── sqlalchemy_library_repo.py
│           ├── github_client.py         # GitHub API 클라이언트
│           ├── gitlab_client.py         # GitLab API 클라이언트
│           ├── deps_dev_client.py       # deps.dev 전이 의존성 클라이언트
│           └── parsers/
│               ├── python_parser.py
│               ├── nodejs_parser.py
│               ├── java_parser.py       # ecosystem=gradle/maven 분리
│               ├── go_parser.py
│               ├── ruby_parser.py
│               └── dotnet_parser.py
│
├── service-b-nvd-sync/                  # Advisory BC
│   └── app/
│       ├── domain/
│       │   ├── entities/
│       │   │   ├── cve_entry.py         # CVEEntry Aggregate Root
│       │   │   ├── cpe_match.py         # CPEMatch Entity
│       │   │   └── sync_history.py      # SyncHistory Entity
│       │   ├── value_objects/
│       │   │   ├── cve_id.py            # CVEId (형식 검증)
│       │   │   ├── version_range.py     # VersionRange (범위 비교)
│       │   │   └── osv_alias.py         # OSV ID (GHSA-xxxx 등)
│       │   └── services/
│       │       └── version_range_service.py  # 버전 범위 비교 Domain Service
│       ├── application/
│       │   ├── commands/
│       │   │   ├── sync_cve_list_v5.py  # CVE List V5 bulk 수집 Command
│       │   │   ├── sync_nvd_incremental.py  # NVD 증분 Command
│       │   │   └── sync_osv_mapping.py  # OSV 매핑 Command
│       │   └── services/
│       │       └── sync_orchestrator.py
│       └── infrastructure/
│           ├── cve_list_v5_client.py    # GitHub clone 기반 bulk 수집
│           ├── nvd_api_client.py        # NVD REST API v2.0
│           └── osv_api_client.py        # OSV.dev querybatch API
│
├── service-c-analyzer/                  # Vulnerability BC
│   └── app/
│       ├── domain/
│       │   ├── entities/
│       │   │   ├── vulnerability_result.py  # VulnerabilityResult Aggregate
│       │   │   ├── vuln_action.py       # VulnAction Entity
│       │   │   └── admin_note.py        # AdminNote Entity
│       │   ├── value_objects/
│       │   │   ├── vuln_status.py       # VulnStatus Enum
│       │   │   └── severity_level.py    # SeverityLevel Enum
│       │   └── services/
│       │       ├── cpe_matcher.py       # CPE 매핑 Domain Service
│       │       └── osv_matcher.py       # OSV PURL 매핑 Domain Service
│       ├── application/
│       │   ├── commands/
│       │   │   ├── run_analysis.py      # 분석 실행 Command
│       │   │   └── update_vuln_status.py
│       │   └── queries/
│       │       ├── get_vulnerabilities.py
│       │       └── get_project_vulns.py
│       └── infrastructure/
│           ├── osv_api_client.py        # OSV querybatch
│           └── llm_agent_client.py      # Service D 클라이언트
│
├── service-d-llm-agent/                 # LLM BC
│   └── app/
│       ├── domain/
│       │   ├── entities/
│       │   │   └── llm_advice.py        # LLMAdvice Aggregate
│       │   └── services/
│       │       └── prompt_builder.py    # 프롬프트 생성 Domain Service
│       └── infrastructure/
│           ├── openai_provider.py
│           └── anthropic_provider.py
│
├── service-e-admin/                     # Identity + UI BC
│   ├── backend/
│   │   └── app/
│   │       ├── domain/
│   │       │   └── entities/
│   │       │       └── user.py          # User (Entra ID 연동)
│   │       ├── application/
│   │       │   └── dependencies.py      # Entra ID 토큰 검증 DI
│   │       └── infrastructure/
│   │           └── auth/
│   │               └── entra_id.py      # MSAL Python 토큰 검증
│   └── frontend/
│       └── src/
│           ├── auth/
│           │   ├── msalConfig.ts        # MSAL.js 설정
│           │   ├── AuthProvider.tsx     # MsalProvider 래핑
│           │   └── useAuth.ts           # 인증 훅
│           └── pages/ ...
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 7. DB 스키마 (DDD 반영)

### 7.1 주요 테이블 변경 사항

```sql
-- Advisory BC: OSV 연동 필드 추가
ALTER TABLE cve_entries ADD COLUMN osv_id VARCHAR(50);           -- GHSA-xxxx
ALTER TABLE cve_entries ADD COLUMN source VARCHAR(20);           -- 'cve_list_v5'|'nvd'|'osv'
ALTER TABLE cve_entries ADD COLUMN cvss_source VARCHAR(10);      -- 'nvd'|'osv'

-- Advisory BC: OSV 패키지 매핑 테이블 (신규)
CREATE TABLE osv_package_matches (
    id              INTEGER PRIMARY KEY,
    cve_id          VARCHAR(20) NOT NULL REFERENCES cve_entries(cve_id),
    osv_vuln_id     VARCHAR(50),                                 -- OSV 자체 ID
    ecosystem       VARCHAR(20) NOT NULL,                        -- PyPI/npm/Maven 등
    package_name    VARCHAR(200) NOT NULL,
    purl            VARCHAR(500),
    version_introduced VARCHAR(100),
    version_fixed   VARCHAR(100),
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_osv_ecosystem_package (ecosystem, package_name)
);

-- Identity BC: Entra ID 연동 (users 테이블 변경)
-- 기존 password_hash 제거, Entra ID oid 추가
CREATE TABLE users (
    id              INTEGER PRIMARY KEY,
    entra_oid       VARCHAR(36) UNIQUE NOT NULL,                 -- Entra ID Object ID
    email           VARCHAR(200) NOT NULL,
    display_name    VARCHAR(200),
    entra_roles     JSON,                                        -- Entra ID App Roles
    last_login_at   DATETIME,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- 기존 자체 password/JWT 관련 테이블 제거
```

---

## 8. 개발 Task 계획

### Phase 0: 기반 구조 (1일)

- [ ] DDD 기반 디렉토리 구조 생성
- [ ] Shared Kernel Value Objects 구현 (SemanticVersion, PackageURL, CVEId 등)
- [ ] Domain Event 기본 클래스 구현
- [ ] Docker Compose 기본 설정
- [ ] Entra ID App Registration 설정

### Phase 1: Service A - 형상관리 수집 (3일)

- [ ] Project / Repository / Snapshot Aggregate 구현
- [ ] GitHub / GitLab API 클라이언트
- [ ] 언어별 파서 (ecosystem 정확도 개선 포함)
- [ ] deps.dev 전이 의존성 클라이언트
- [ ] Webhook 수신 및 서명 검증

### Phase 2: Service B - 취약점 DB 수집 (3일)

- [ ] CVEEntry Aggregate 구현
- [ ] **CVE List V5 GitHub bulk 수집 클라이언트** (핵심 신규)
- [ ] NVD API 증분 수집 클라이언트 (CVSS 보강 전용)
- [ ] **OSV.dev querybatch 클라이언트** (핵심 신규)
- [ ] 삼중 소스 동기화 오케스트레이터
- [ ] daily delta 스케줄러

### Phase 3: Service C - 취약점 도출 (3일)

- [ ] VulnerabilityResult Aggregate 구현
- [ ] OSV 기반 1차 매핑 서비스
- [ ] NVD CPE 기반 2차 fallback 매핑
- [ ] 취약점 상태 관리 (CQRS 적용)
- [ ] Service D 연동 (LLM 조치법 요청)

### Phase 4: Service D - LLM Agent (2일)

- [ ] LLMAdvice Aggregate 구현
- [ ] OpenAI / Anthropic 프로바이더
- [ ] 프롬프트 빌더 Domain Service
- [ ] CVE ID 기반 응답 캐싱 (7일 TTL)

### Phase 5: Service E - 관리자 UI (5일)

**Backend:**
- [ ] Entra ID MSAL Python 토큰 검증 구현
- [ ] Role 기반 접근 제어 (require_role 데코레이터)
- [ ] 전체 API 프록시 + 직접 DB 조회 API

**Frontend:**
- [ ] MSAL.js 설정 및 MsalProvider 래핑
- [ ] 로그인 흐름 (Microsoft 로그인 버튼)
- [ ] Role 기반 UI 조건부 렌더링
- [ ] 대시보드 / 프로젝트 / 취약점 / CVE 화면

### Phase 6: 통합 및 테스트 (2일)

- [ ] Docker Compose 전체 통합 기동
- [ ] 삼중 소스 수집 E2E 테스트
- [ ] Entra ID 인증 E2E 테스트
- [ ] 성능 테스트 (CVE List V5 초기 수집 속도)

---

## 9. 기술 스택

| 구분 | 기술 | 버전 |
|------|------|------|
| 언어 | Python | 3.12.x |
| Web Framework | FastAPI | 0.115.x |
| ORM | SQLAlchemy | 2.0.x |
| DB Migration | Alembic | 1.14.x |
| HTTP Client | httpx | 0.28.x |
| 스케줄러 | APScheduler | 3.10.x |
| **인증** | **msal (Python)** | **1.31.x** |
| **인증 (Frontend)** | **@azure/msal-browser** | **3.x** |
| LLM | openai, anthropic | 최신 안전 버전 |
| Git 연동 | GitPython | 3.1.x |
| 컨테이너 | Docker Compose | 최신 |
| Frontend | React + TypeScript | 18.x |
| Frontend Build | Vite | 6.x |
| **CVE 수집** | **GitPython (CVE List V5)** | **3.1.x** |
| **패키지 매핑** | **OSV.dev API (httpx)** | - |

---

## 10. 일정 및 우선순위

| Phase | 내용 | 기간 | 담당 |
|-------|------|------|------|
| Phase 0 | 기반 구조 + Entra ID 설정 | 1일 | - |
| Phase 1 | Service A (형상관리 수집) | 3일 | - |
| Phase 2 | Service B (삼중 소스 수집) | 3일 | - |
| Phase 3 | Service C (취약점 도출) | 3일 | - |
| Phase 4 | Service D (LLM Agent) | 2일 | - |
| Phase 5 | Service E (관리자 UI + Entra ID 인증) | 5일 | - |
| Phase 6 | 통합 테스트 | 2일 | - |
| **합계** | | **약 19일** | |

---

## 11. 참고 오픈소스

| 프로젝트 | 참고 목적 | URL |
|---------|---------|-----|
| Dependency-Track (OWASP) | 전체 아키텍처, 다중 소스 통합 방식 | github.com/DependencyTrack/dependency-track |
| grype-db (Anchore) | NVD + OSV + GHSA 통합 DB 빌더 로직 | github.com/anchore/grype-db |
| trivy-db (Aqua) | 생태계별 취약점 DB 구성 방식 | github.com/aquasecurity/trivy-db |
| CVE List V5 | 공식 CVE JSON 데이터 | github.com/CVEProject/cvelistV5 |
| OSV Schema | OSV 데이터 형식 표준 | github.com/ossf/osv-schema |