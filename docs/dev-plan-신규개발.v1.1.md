# MSA 기반 통합 취약점 관리 시스템 — VND-CHECK 개발 계획서

> **문서 버전**: v1.1 (레지스트리 환경 설정 설계 추가)  
> **작성 기준일**: 2026-02-24  
> **아키텍처 기준**: MSA (Microservice Architecture)  
> **개발 환경**: Python 3.12 / FastAPI / Docker Compose  
> **데이터베이스**: SQLite (개발) → PostgreSQL (운영)  
> **예상 개발 기간**: 약 26일

---

## 목차

1. [시스템 개요](#1-시스템-개요)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [서비스별 설계](#3-서비스별-설계)
4. [요구사항 정의](#4-요구사항-정의)
5. [데이터베이스 설계](#5-데이터베이스-설계)
6. [보안 설계](#6-보안-설계)
7. [역할별 권한 체계](#7-역할별-권한-체계)
8. [긴급 Push 알림 기능 설계](#8-긴급-push-알림-기능-설계)
9. [파트별 레지스트리 환경 설정 설계](#9-파트별-레지스트리-환경-설정-설계)
10. [전이 의존성 수집 설계](#10-전이-의존성-수집-설계)
11. [배포 구조](#11-배포-구조)
12. [기술 스택 및 라이브러리 버전](#12-기술-스택-및-라이브러리-버전)
13. [개발 계획](#13-개발-계획)
14. [향후 확장 고려사항](#14-향후-확장-고려사항)

---

## 1. 시스템 개요

### 1.1 개발 목적

VND-CHECK는 기업의 소프트웨어 프로젝트에 대한 보안 취약점을 통합 관리하는 MSA 기반 플랫폼입니다. GitHub/GitLab 형상관리 저장소를 자동 분석하여 사용 중인 라이브러리의 보안 취약점을 식별하고, 컨테이너 이미지 취약점까지 통합 관리하며, LLM을 활용한 조치법을 제공합니다.

### 1.2 이해관계자 및 역할

| 역할 | 명칭 | 설명 |
|------|------|------|
| **AP 파트** | 개발팀 담당자 | 본인 파트 프로젝트의 취약점 현황 확인 및 조치 수행 |
| **거버닝 파트** | 보안 담당자 | 전체 취약점 현황 모니터링, 조치 승인/반려, 긴급 알림 발송 |
| **관리 파트** | 시스템 관리자 | 전체 시스템 설정 및 관리, 사용자/API Key 관리 |

### 1.3 개발 원칙

- Python 3.12 사용, 모든 라이브러리는 NVD 취약점 미등록 최신 안전 버전 사용
- FastAPI 기반 REST API 서비스 구성 (백엔드)
- Admin UI: FastAPI + Jinja2 SSR + AdminLTE 3.x (Bootstrap 5 기반) — React SPA 미사용
- SQLAlchemy 2.x ORM 사용 (SQLite ↔ PostgreSQL 전환 용이한 구조)
- Docker Compose 기반 전체 서비스 통합 기동
- 각 서비스는 독립적으로 개발·배포 가능한 마이크로서비스 구조

---

## 2. 전체 아키텍처

### 2.1 서비스 구성

| 서비스 | 컨테이너명 | 포트 | 역할 |
|--------|-----------|------|------|
| Service A | vnd-collector | 8001 | GitHub/GitLab 저장소 라이브러리 수집 및 전이 의존성 분석 |
| Service B | vnd-cve-sync | 8002 | CVE List V5 GitHub에서 취약점 데이터 수집 및 동기화 |
| Service C | vnd-analyzer | 8003 | OSV.dev QueryBatch 기반 취약점 매핑 및 도출 |
| Service D | vnd-llm-agent | 8004 | LLM API 연동 취약점 조치법 자동 생성 |
| Service E | vnd-admin | 8080 | 관리자 UI (AdminLTE 3 SSR, 역할별 대시보드) |
| Service F | vnd-image-scanner | 8005 | Trivy CLI 기반 컨테이너 이미지 취약점 스캔 |

### 2.2 전체 구성도

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Docker Compose Network                          │
│                                                                         │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │  Service A   │    │  Service B   │    │       Service C          │  │
│  │ 형상관리 수집 │    │ CVE 수집     │    │    취약점 도출·저장      │  │
│  │  :8001       │    │ (CVE List V5 │    │       :8003              │  │
│  │              │    │  + OSV.dev)  │    │                          │  │
│  │              │    │   :8002      │    │                          │  │
│  └──────┬───────┘    └──────┬───────┘    └──────────┬───────────────┘  │
│         │                   │                        │                  │
│         └───────────────────┴──────────┬─────────────┘                  │
│                                        │                                │
│                              ┌─────────▼──────────┐                    │
│                              │    SQLite DB        │                    │
│                              │  (→ PostgreSQL)     │                    │
│                              └────────────────────┘                    │
│                                                                         │
│  ┌──────────────┐    ┌──────────────────────────────────────────────┐  │
│  │  Service D   │◄───│              Service C                       │  │
│  │  LLM Agent   │    │         (취약점 도출 시 호출)                │  │
│  │   :8004      │    └──────────────────────────────────────────────┘  │
│  └──────────────┘                                                       │
│                                                                         │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  Service F   컨테이너 이미지 취약점 스캔 (Trivy CLI)   :8005   │    │
│  └────────────────────────────────────────────────────────────────┘    │
│                                                                         │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  Service E   관리자 UI (FastAPI + Jinja2 + AdminLTE 3.x) :8080 │    │
│  └────────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────┘

외부 연동:
  - GitHub API / GitLab API            →  Service A
  - CVE List V5 GitHub (git clone)     →  Service B
  - OSV.dev QueryBatch API             →  Service C
  - deps.dev API                       →  Service A (전이 의존성)
  - Docker Hub / ghcr.io / GitLab / Harbor  →  Service F
  - OpenAI API / Anthropic API         →  Service D
```

### 2.3 내부 데이터 흐름

```
[형상 변경 감지 흐름]
GitHub/GitLab Webhook → Service A → deps.dev API (전이 의존성)
                     → Dockerfile FROM 파싱 → Service F Base Image 자동 등록
                     → DB 저장 → Service C 트리거 알림

[CVE 업데이트 흐름]
스케줄러(매일 02:00 KST) → Service B → CVE List V5 GitHub delta ZIP 다운로드
                        → JSON 파싱 → DB 저장 → Service C 트리거 알림

[취약점 도출 흐름]
Service C → Service A DB 조회 (라이브러리 목록)
         → PURL 생성 → OSV.dev QueryBatch API (1,000개 단위)
         → 취약점 매핑 → CVE List V5 CVSS 보강
         → Service D 호출 (LLM 조치법 생성)
         → 결과 DB 저장

[이미지 스캔 흐름]
Service E (수동 스캔) 또는 스케줄러 → Service F
→ Trivy CLI 실행 (subprocess)
→ 스캔 결과 파싱 → image_vulnerabilities DB 저장

[긴급 Push 알림 흐름]
거버닝 파트 → Service E (알림 작성/발송)
→ push_notifications DB 저장
→ notification_reads 레코드 생성 (대상 사용자별)
→ AP 파트 로그인 시 미확인 알림 배지 표시
→ AP 파트 확인 처리 → acknowledged_at 업데이트
```

---

## 3. 서비스별 설계

### 3.1 Service A — 형상관리 라이브러리 수집 서비스 (`vnd-collector`)

GitHub/GitLab 저장소에서 의존성 파일을 수집하여 라이브러리 정보 및 전이 의존성을 DB에 저장합니다. Webhook 이벤트 또는 주기적 폴링으로 트리거됩니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8001 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, GitPython, httpx |
| 트리거 | GitHub/GitLab Webhook (push/merge 이벤트) 또는 주기 폴링 (기본 1시간) |

#### 지원 언어 및 의존성 파일

| 언어 | 의존성 파일 | ecosystem 값 | 전이 의존성 |
|------|-----------|-------------|------------|
| Python | requirements.txt, pyproject.toml, Pipfile, setup.py | `pypi` | ✅ deps.dev |
| Node.js | package.json, package-lock.json, yarn.lock | `npm` | ✅ deps.dev |
| Java (Maven) | pom.xml | `maven` | ✅ deps.dev |
| Java (Gradle) | build.gradle, build.gradle.kts | `gradle` | ✅ deps.dev (MAVEN 시스템) |
| Go | go.mod, go.sum | `go` | ✅ deps.dev |
| Ruby | Gemfile, Gemfile.lock | `gem` | ✅ deps.dev (RUBYGEMS 시스템) |
| .NET | *.csproj, Directory.Packages.props | `nuget` | ✅ deps.dev |
| Container | Dockerfile | — | Service F 연동 (FROM 절 자동 파싱) |

#### 주요 기능

- GitHub/GitLab API 인증 (PAT, OAuth) 및 Public/Private 저장소 지원 (401/403 시 토큰 없이 재시도 fallback)
- 언어별 의존성 파일 파싱 — 직접 의존성 추출 및 ecosystem 정확한 값 저장
- 전이 의존성 재귀 수집: deps.dev API 비동기 병렬 호출 (`asyncio.gather`, `max_depth=5`, in-memory `seen_set`으로 순환 차단)
- 라이브러리 계층 구조 저장 (`library_dependencies` 테이블, Adjacency List)
- Dockerfile `FROM` 절 자동 파싱 → Service F Base Image 자동 등록 API 호출
- Webhook 수신 (HMAC-SHA256 서명 검증) 및 폴링 방식 백업
- 스냅샷 이력 관리 (commit hash 기준 증분 저장)

#### 서비스 디렉토리 구조

```
service-a-collector/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── projects.py
│   │   ├── repositories.py
│   │   └── webhooks.py
│   ├── services/
│   │   ├── github_service.py       # 401/403 fallback 포함
│   │   ├── gitlab_service.py
│   │   ├── collector_service.py    # 전이 의존성 + Dockerfile 파싱
│   │   └── deps_dev_client.py      # deps.dev API 클라이언트
│   ├── parsers/
│   │   ├── base_parser.py
│   │   ├── python_parser.py
│   │   ├── nodejs_parser.py
│   │   ├── java_parser.py          # gradle ecosystem 분리
│   │   ├── go_ruby_parser.py
│   │   ├── dotnet_parser.py
│   │   └── dockerfile_parser.py    # FROM 절 파싱
│   ├── models/
│   └── schemas/
├── requirements.txt
└── Dockerfile
```

#### REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | /api/v1/projects | 프로젝트 목록 조회 |
| POST | /api/v1/projects | 프로젝트 등록 |
| GET | /api/v1/projects/{id} | 프로젝트 상세 조회 |
| PUT | /api/v1/projects/{id} | 프로젝트 수정 |
| DELETE | /api/v1/projects/{id} | 프로젝트 삭제 |
| POST | /api/v1/projects/{id}/analyze | 수동 분석 트리거 (의존성 수집) |
| GET | /api/v1/projects/{id}/libraries | 라이브러리 목록 (flat) |
| GET | /api/v1/projects/{id}/libraries/tree | 라이브러리 계층 트리 |
| GET | /api/v1/projects/{id}/snapshots | 스냅샷 이력 |
| GET | /api/v1/libraries/{lib_id}/dependents | 역추적: 해당 라이브러리 사용 부모 조회 |
| POST | /webhooks/github | GitHub Webhook 수신 |
| POST | /webhooks/gitlab | GitLab Webhook 수신 |
| GET | /health | 헬스체크 |

---

### 3.2 Service B — CVE 수집 서비스 (`vnd-cve-sync`)

CVE List V5 GitHub 저장소에서 CVE 취약점 정보를 수집하여 DB에 저장합니다. NVD API 의존성이 없으며 Rate Limit 없이 전체/증분 수집을 수행합니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8002 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx, GitPython |
| 트리거 | 초기 전체 수집 (git clone) + 매일 02:00 KST 증분 업데이트 (daily delta ZIP) |

#### CVE 수집 방식

| 항목 | 내용 |
|------|------|
| 데이터 소스 | CVE List V5 GitHub (`https://github.com/CVEProject/cvelistV5`) |
| 초기 전체 수집 | `git clone`으로 전체 저장소 다운로드 → JSON 파일 재귀 파싱 (약 25만+ CVE) |
| 증분 수집 | 매일 02:00 KST — daily delta ZIP 다운로드 및 파싱 (실패 시 최대 3회 재시도) |
| CVSS 보강 | CVE List V5 내장 v3.1/v4.0 (우선) → OSV.dev severity → None (fallback) |
| Rate Limit | 없음 (공개 git 저장소 기반, API Key 불필요) |

#### CVE JSON 파싱 구조

```
저장소 경로: cves/{year}/{range}/CVE-YYYY-NNNNN.json
파싱 필드: cveId, descriptions, metrics (cvssV3_1, cvssV4_0), weaknesses, references
```

#### 저장 데이터 (`cve_entries`)

| 필드 | 설명 |
|------|------|
| cve_id | CVE 식별자 (예: CVE-2024-12345) |
| description | 취약점 설명 (영문) |
| cvss_v3_score / cvss_v3_vector | CVSS v3.1 점수 및 벡터 |
| cvss_v4_score / cvss_v4_vector | CVSS v4.0 점수 및 벡터 (있는 경우) |
| severity | CRITICAL / HIGH / MEDIUM / LOW / NONE |
| published_date / last_modified_date | 공개일 / 수정일 |
| cwe_ids | CWE 식별자 목록 |
| reference_urls | 참조 URL 목록 |

#### 서비스 디렉토리 구조

```
service-b-cve-sync/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── cve_sync.py          # 동기화 API
│   │   └── cve.py               # CVE 조회 API
│   ├── services/
│   │   ├── cve_list_v5_client.py  # CVE List V5 GitHub 클라이언트
│   │   ├── sync_service.py        # 동기화 오케스트레이션
│   │   └── scheduler_service.py   # 스케줄러
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/sync/full | 전체 CVE List V5 동기화 트리거 |
| POST | /api/v1/sync/incremental | 증분 동기화 트리거 (delta ZIP) |
| GET | /api/v1/sync/history | 동기화 이력 조회 |
| GET | /api/v1/cves | CVE 목록 조회 (검색/필터) |
| GET | /api/v1/cves/{cve_id} | CVE 상세 조회 |
| GET | /health | 헬스체크 |

---

### 3.3 Service C — 취약점 도출 서비스 (`vnd-analyzer`)

Service A에서 수집한 라이브러리 정보를 OSV.dev QueryBatch API를 통해 CVE와 매핑하고 취약점을 도출합니다. Service D(LLM Agent)를 연동하여 조치법을 자동 생성합니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8003 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |
| 트리거 | Service A/B 데이터 변경 이벤트 또는 관리자 수동 실행 |

#### OSV.dev QueryBatch 기반 취약점 매핑

| 항목 | 내용 |
|------|------|
| API | `POST https://api.osv.dev/v1/querybatch` |
| 요청 방식 | 라이브러리 목록 → PURL 생성 → 배치 요청 (최대 1,000개/요청) |
| 결과 | OSV ID + 연관 CVE ID + 영향 받는 버전 범위 |
| API 비용 | 무료 공개 API (인증 불필요) |

```json
// 요청 예시
{
  "queries": [
    { "package": { "purl": "pkg:pypi/requests@2.31.0" } },
    { "package": { "purl": "pkg:npm/lodash@4.17.20" } },
    { "package": { "purl": "pkg:maven/org.springframework.boot/spring-boot@3.2.0" } }
  ]
}
```

#### ecosystem → PURL 타입 매핑

| ecosystem 값 | PURL 타입 | 비고 |
|-------------|----------|------|
| pypi | pypi | |
| npm | npm | |
| maven | maven | |
| gradle | maven | Gradle 패키지는 Maven Central 기준 |
| go | golang | |
| gem | gem | |
| nuget | nuget | |

#### 서비스 디렉토리 구조

```
service-c-analyzer/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── analysis.py
│   │   └── vulnerabilities.py
│   ├── services/
│   │   ├── analyzer_service.py
│   │   ├── osv_client.py          # OSV.dev QueryBatch 클라이언트
│   │   ├── purl_generator.py      # PURL 생성 유틸리티
│   │   ├── cvss_enricher.py       # CVSS 보강 로직
│   │   ├── llm_client.py
│   │   └── collector_client.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### REST API 엔드포인트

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
| POST | /api/v1/vulnerabilities/{id}/approve | 조치 승인 의견 등록 |
| POST | /api/v1/vulnerabilities/{id}/reject | 조치 반려 의견 등록 |
| GET | /health | 헬스체크 |

---

### 3.4 Service D — LLM Agent 연동 서비스 (`vnd-llm-agent`)

LLM API를 활용하여 취약점 CVE 정보 기반으로 조치법을 자동 생성합니다. Service C의 API 호출로 트리거됩니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8004 |
| 기술 스택 | Python 3.12, FastAPI, openai, anthropic |
| 트리거 | Service C의 API 호출 |

#### 주요 기능

| 항목 | 내용 |
|------|------|
| 지원 LLM | OpenAI (GPT-4o, GPT-4o-mini), Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku) |
| 입력 | CVE ID, 설명, CVSS Score, 영향 받는 라이브러리 정보 |
| 출력 | 구조화된 조치법 (마크다운 형식) |
| 응답 캐싱 | CVE ID 기준 캐싱, TTL 기본 7일 |
| API Key 관리 | Service E를 통해 활성 LLM 제공자 및 Key 동적 로드 |
| 확장성 | 플러그인 구조로 추후 LLM 제공자 추가 가능 |

#### REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/advice | 취약점 조치법 생성 |
| GET | /api/v1/advice/{cve_id} | 캐시된 조치법 조회 |
| DELETE | /api/v1/advice/{cve_id}/cache | 캐시 삭제 |
| GET | /api/v1/providers | 사용 가능한 LLM 제공자 목록 |
| GET | /health | 헬스체크 |

---

### 3.5 Service E — 관리자 UI 서비스 (`vnd-admin`)

FastAPI + Jinja2 SSR + AdminLTE 3.x 기반의 관리자 UI를 제공합니다. 역할별 권한에 따라 접근 가능한 기능이 분리됩니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8080 (단일 포트, SSR) |
| 기술 스택 | Python 3.12, FastAPI + Jinja2, AdminLTE 3.x (Bootstrap 5) |
| 렌더링 | 서버사이드 렌더링 (SSR) — 빌드 도구 불필요 |

#### 주요 화면 구성

| 페이지 | 경로 | 설명 |
|--------|------|------|
| 로그인 | `/login` | JWT 인증 |
| 대시보드 | `/` | 취약점 현황 요약 (Chart.js 심각도별 도넛 차트, 프로젝트별 바 차트) |
| 프로젝트 목록 | `/projects` | DataTables 서버사이드 페이징, 의존성 수집·취약점 분석 버튼, 분석 상태 배지 |
| 프로젝트 상세 | `/projects/{id}` | 상세 정보 + 라이브러리 목록 + 취약점 요약 |
| 프로젝트 등록/수정 | `/projects/new`, `/projects/{id}/edit` | CRUD (관리 파트 전용) |
| 취약점 목록 | `/vulnerabilities` | 전체 취약점 목록 (DataTables) |
| 취약점 상세 | `/vulnerabilities/{id}` | CVE 정보 + LLM 조치법(marked.js) + 관리자 조치법 + 조치 일정 |
| CVE 목록 | `/cve` | CVE List V5 전체 목록 조회/검색/필터 |
| CVE 상세 | `/cve/{cve_id}` | CVE 상세 + LLM 조치법 + 관리자 조치법 |
| CVE 동기화 현황 | `/cve-sync` | CVE List V5 수집 이력 및 수동 동기화 |
| 이미지 목록 | `/images` | 컨테이너 이미지 목록 및 스캔 상태 (파트 필터 포함) |
| 이미지 상세 | `/images/{id}` | 이미지 취약점 상세 및 스캔 이력 |
| **레지스트리 마스터 관리** | `/registries` | 전체 레지스트리 마스터 등록/수정/삭제 (관리 파트 전용) |
| **파트별 레지스트리 환경 설정** | `/registry-envs` | 파트-레지스트리 환경 연결 설정 (관리 파트 전용) |
| **파트별 레지스트리 환경 상세** | `/registry-envs/parts/{part_id}` | 특정 파트의 레지스트리 환경 현황 및 설정 |
| API Key 관리 | `/api-keys` | LLM Key, GitHub/GitLab Token 관리 |
| 사용자 관리 | `/users` | 사용자 등록/수정/삭제/역할 지정 (관리 파트 전용) |
| 알림 관리 | `/notifications` | 긴급 Push 알림 발송/이력/수신 현황 |
| 감사 로그 | `/audit-logs` | 시스템 감사 로그 조회 (관리 파트 전용) |

#### UI 기술 스택

| 구분 | 기술 | 버전 | 비고 |
|------|------|------|------|
| 템플릿 엔진 | Jinja2 | 3.x | FastAPI 통합 SSR |
| UI 프레임워크 | AdminLTE | 3.x | Bootstrap 5 기반 |
| 테이블 | DataTables | 최신 | 서버사이드 페이징 |
| 차트 | Chart.js | 최신 | 대시보드 차트 |
| 마크다운 렌더링 | marked.js | 최신 | LLM 조치법 렌더링 |
| 빌드 도구 | 불필요 | — | CDN 및 정적 파일 직접 제공 |

#### 서비스 디렉토리 구조

```
service-e-admin/
├── app/
│   ├── main.py
│   ├── api/
│   ├── templates/                   # Jinja2 HTML 템플릿
│   │   ├── base.html                # AdminLTE 3 기본 레이아웃
│   │   ├── dashboard.html
│   │   ├── projects/
│   │   ├── vulnerabilities/
│   │   ├── cve/
│   │   ├── images/
│   │   ├── registries/              # 레지스트리 마스터 관리
│   │   │   ├── list.html            # 레지스트리 마스터 목록
│   │   │   ├── form.html            # 레지스트리 등록/수정 (유형별 동적 폼)
│   │   │   └── test_result.html     # 연결 테스트 결과
│   │   ├── registry_envs/           # 파트별 레지스트리 환경 설정
│   │   │   ├── list.html            # 전체 파트-레지스트리 환경 목록
│   │   │   ├── part_detail.html     # 특정 파트 환경 현황
│   │   │   └── form.html            # 파트-레지스트리 연결 설정 폼
│   │   └── notifications/
│   └── static/
│       ├── adminlte/                # AdminLTE 3 정적 파일
│       ├── plugins/                 # DataTables, Chart.js, marked.js
│       └── custom/                  # 커스텀 CSS/JS
└── Dockerfile
```

#### Backend API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | /api/v1/projects/{id}/libraries | Service A 프록시 |
| GET | /api/v1/projects/{id}/libraries/tree | Service A tree 프록시 |
| GET | /api/v1/vulnerabilities | 취약점 목록 (역할 기반 필터) |
| GET | /api/v1/vulnerabilities/{id} | 취약점 상세 |
| POST | /api/v1/vulnerabilities/{id}/approve | 조치 승인 의견 등록 |
| POST | /api/v1/vulnerabilities/{id}/reject | 조치 반려 의견 등록 |
| GET | /api/v1/cves | CVE 목록 조회 |
| GET | /api/v1/cves/{cve_id} | CVE 상세 |
| GET | /api/v1/cves/{cve_id}/advice | LLM 조치법 조회 |
| POST | /api/v1/cves/{cve_id}/notes | CVE 조치법 등록 |
| PUT | /api/v1/cves/{cve_id}/notes/{note_id} | CVE 조치법 수정 |
| DELETE | /api/v1/cves/{cve_id}/notes/{note_id} | CVE 조치법 삭제 (관리 파트) |
| GET | /api/v1/cve-sync/history | CVE 동기화 이력 |
| POST | /api/v1/cve-sync/full | CVE 전체 동기화 트리거 |
| POST | /api/v1/cve-sync/incremental | CVE 증분 동기화 트리거 |
| GET | /api/v1/images | 이미지 목록 (파트 필터 포함) |
| POST | /api/v1/images | 이미지 등록 |
| GET | /api/v1/images/{id} | 이미지 상세 |
| DELETE | /api/v1/images/{id} | 이미지 삭제 |
| POST | /api/v1/images/{id}/scan | 이미지 스캔 실행 |
| GET | /api/v1/images/{id}/vulnerabilities | 이미지 취약점 목록 |
| GET | /api/v1/images/{id}/history | 이미지 스캔 이력 |
| **레지스트리 마스터 관리** | | |
| GET | /api/v1/registries | 레지스트리 마스터 목록 |
| POST | /api/v1/registries | 레지스트리 마스터 등록 (관리 파트) |
| GET | /api/v1/registries/{id} | 레지스트리 마스터 상세 |
| PUT | /api/v1/registries/{id} | 레지스트리 마스터 수정 |
| DELETE | /api/v1/registries/{id} | 레지스트리 마스터 삭제 |
| POST | /api/v1/registries/{id}/test | 레지스트리 연결 테스트 |
| **파트별 레지스트리 환경 설정** | | |
| GET | /api/v1/registry-envs | 전체 파트-레지스트리 환경 목록 (관리 파트) |
| GET | /api/v1/registry-envs/parts/{part_id} | 특정 파트 레지스트리 환경 조회 |
| POST | /api/v1/registry-envs | 파트-레지스트리 환경 연결 등록 |
| PUT | /api/v1/registry-envs/{id} | 파트-레지스트리 환경 수정 |
| DELETE | /api/v1/registry-envs/{id} | 파트-레지스트리 환경 연결 해제 |
| POST | /api/v1/registry-envs/{id}/test | 파트 레지스트리 환경 연결 테스트 |
| GET | /api/v1/notifications | 발송 이력 목록 |
| POST | /api/v1/notifications | 알림 발송 |
| GET | /api/v1/notifications/{id} | 알림 상세 + 수신 현황 |
| GET | /api/v1/notifications/my | 내 수신 알림 목록 |
| GET | /api/v1/notifications/my/unread-count | 미확인 알림 수 |
| PATCH | /api/v1/notifications/{id}/read | 읽음 처리 |
| PATCH | /api/v1/notifications/{id}/acknowledge | 확인 완료 처리 |

---

### 3.6 Service F — 컨테이너 이미지 취약점 스캔 서비스 (`vnd-image-scanner`)

Trivy CLI 기반으로 컨테이너 이미지의 OS 패키지, 언어 패키지, 설정 취약점을 통합 스캔합니다. Service A의 Dockerfile 파싱 결과를 통해 Base Image를 자동 등록할 수 있습니다.

| 항목 | 내용 |
|------|------|
| 포트 | 8005 |
| 기술 스택 | Python 3.12, FastAPI, subprocess (Trivy CLI 호출), APScheduler, cryptography |
| 트리거 | 수동 스캔 실행 / Service A Dockerfile 파싱 시 자동 등록 / 스케줄 스캔 |

#### 지원 스캔 대상

| 스캔 대상 | 설명 |
|----------|------|
| OS 패키지 | ubuntu, debian, alpine, centos 등 Base Image OS 패키지 |
| 언어 패키지 | Python pip, Node.js npm, Java jar/war, Go binary 등 |
| 설정 취약점 | Dockerfile 보안 설정 미흡 (Trivy misconfiguration 스캔) |

#### 지원 레지스트리

| 레지스트리 유형 | 식별 코드 | 유형 | 인증 방식 | 비고 |
|--------------|---------|------|---------|------|
| Docker Hub | `dockerhub` | Public / Private | username + password 또는 access token | `docker.io` prefix |
| GitHub Container Registry | `ghcr` | Private | GitHub Personal Access Token | `ghcr.io` prefix |
| GitLab Registry | `gitlab` | Private | GitLab Personal Access Token | `registry.gitlab.com` prefix |
| Harbor (사내 프라이빗) | `harbor` | Private | username + password | 커스텀 URL 지정 |
| Nexus Repository Pro | `nexus` | Private | username + password 또는 API Token | Docker hosted/proxy 레포지토리, 커스텀 URL + 포트 지정 |
| AWS ECR | `ecr` | Private | AWS Access Key + Secret Key + Region | `amazonaws.com` prefix |
| Generic Docker Registry | `generic` | Private | username + password (optional) | TLS 설정 포함 |

> ※ 모든 레지스트리 인증 정보는 AES-256 암호화하여 DB에 저장됩니다.  
> ※ 파트(AP 파트)별로 사용하는 레지스트리 환경이 다를 수 있으므로, 레지스트리는 **파트 단위로 귀속 관리**됩니다.

#### 파트별 레지스트리 해소 로직

이미지 스캔 시 해당 이미지가 속한 파트의 레지스트리 설정을 자동으로 조회하여 인증 정보를 주입합니다.

```
[스캔 실행 흐름]
스캔 요청 (image_id) 
  → container_images 조회 → part_id 확인
  → image_registries 조회 (part_id + registry_id 매칭)
  → registry_type별 Trivy 환경변수 / 설정 파일 생성
  → Trivy CLI 실행 (subprocess)
  → 결과 파싱 → image_vulnerabilities 저장
```

#### Trivy CLI 연동 구현 (레지스트리 유형별)

```python
import subprocess
import json
import os

async def scan_image(full_ref: str, registry: dict | None = None) -> dict:
    """Trivy CLI를 subprocess로 실행 — 레지스트리 유형별 인증 처리"""
    cmd = ["trivy", "image", "--format", "json", "--quiet", full_ref]
    env = os.environ.copy()

    if registry:
        rtype = registry.get("type")

        if rtype in ("dockerhub", "ghcr", "gitlab", "harbor", "nexus", "generic"):
            # 기본 username/password 방식 (Trivy 공통 환경변수)
            env["TRIVY_USERNAME"] = registry["username"]
            env["TRIVY_PASSWORD"] = registry["password_decrypted"]

        elif rtype == "ecr":
            # AWS ECR: AWS CLI 자격증명 환경변수로 전달
            env["AWS_ACCESS_KEY_ID"]     = registry["aws_access_key"]
            env["AWS_SECRET_ACCESS_KEY"] = registry["aws_secret_key"]
            env["AWS_DEFAULT_REGION"]    = registry["aws_region"]

        # Nexus / Harbor / Generic: 자체 서명 인증서 허용 옵션
        if rtype in ("nexus", "harbor", "generic") and registry.get("insecure", False):
            cmd.append("--insecure")

        # 커스텀 레지스트리 URL이 있는 경우 (Harbor, Nexus, Generic)
        if registry.get("registry_url"):
            cmd += ["--registry", registry["registry_url"]]

    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        raise RuntimeError(f"Trivy scan failed: {result.stderr}")
    return json.loads(result.stdout)
```

#### 서비스 디렉토리 구조

```
service-f-image-scanner/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── images.py               # 이미지 CRUD + 스캔 실행
│   │   ├── registries.py           # 레지스트리 관리 (파트별)
│   │   ├── registry_envs.py        # 파트-레지스트리 환경 매핑 관리
│   │   └── scans.py                # 스캔 이력/결과 조회
│   ├── services/
│   │   ├── trivy_service.py        # Trivy CLI subprocess 호출 (유형별 분기)
│   │   ├── registry_service.py     # 레지스트리 인증 관리 (AES-256)
│   │   ├── registry_resolver.py    # 파트 기반 레지스트리 자동 해소
│   │   └── scheduler_service.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/images | 이미지 등록 (파트 귀속 필수) |
| GET | /api/v1/images | 이미지 목록 조회 (파트 필터 지원) |
| GET | /api/v1/images/{id} | 이미지 상세 |
| DELETE | /api/v1/images/{id} | 이미지 삭제 |
| POST | /api/v1/images/{id}/scan | 이미지 스캔 실행 (파트 레지스트리 자동 해소) |
| GET | /api/v1/images/{id}/vulnerabilities | 취약점 목록 |
| GET | /api/v1/images/{id}/history | 스캔 이력 |
| POST | /api/v1/images/auto-register | Service A Dockerfile 파싱 자동 등록 |
| **레지스트리 마스터 관리** | | |
| POST | /api/v1/registries | 레지스트리 마스터 등록 (관리 파트) |
| GET | /api/v1/registries | 레지스트리 마스터 목록 |
| GET | /api/v1/registries/{id} | 레지스트리 마스터 상세 |
| PUT | /api/v1/registries/{id} | 레지스트리 마스터 수정 |
| DELETE | /api/v1/registries/{id} | 레지스트리 마스터 삭제 |
| POST | /api/v1/registries/{id}/test | 레지스트리 연결 테스트 |
| **파트-레지스트리 환경 설정** | | |
| GET | /api/v1/registry-envs | 전체 파트-레지스트리 환경 목록 |
| GET | /api/v1/registry-envs/parts/{part_id} | 특정 파트의 레지스트리 환경 목록 |
| POST | /api/v1/registry-envs | 파트-레지스트리 환경 연결 등록 |
| PUT | /api/v1/registry-envs/{id} | 파트-레지스트리 환경 수정 |
| DELETE | /api/v1/registry-envs/{id} | 파트-레지스트리 환경 연결 해제 |
| POST | /api/v1/registry-envs/{id}/test | 파트 레지스트리 환경 연결 테스트 |
| GET | /health | 헬스체크 |

---

## 4. 요구사항 정의

### 4.1 기능 요구사항

#### Service A 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-A-001 | 형상관리 저장소 연동 | GitHub / GitLab PAT, OAuth 인증 지원. Public/Private 저장소 모두 지원 (401/403 시 토큰 없이 재시도 fallback) |
| REQ-A-002 | 의존성 파일 파싱 | 7개 언어 의존성 파일 파싱. 직접 의존성 추출, ecosystem 정확한 값 저장 |
| REQ-A-003 | 전이 의존성 수집 | deps.dev API 비동기 병렬 재귀 수집 (max_depth=5). Adjacency List 구조 저장 |
| REQ-A-004 | 변경 감지 및 증분 저장 | Webhook 수신 (HMAC-SHA256 서명 검증), 폴링 백업 (기본 1시간 주기), 스냅샷 이력 관리 |
| REQ-A-005 | Dockerfile FROM 절 파싱 | 저장소 내 Dockerfile 탐지 → FROM 절 파싱 → Service F 이미지 자동 등록 API 호출 |

#### Service B 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-B-001 | CVE List V5 초기 전체 수집 | CVE List V5 GitHub 저장소 git clone. 수집 완료 후 git commit hash 기록. 약 25만+ CVE |
| REQ-B-002 | 야간 증분 업데이트 | 매일 02:00 KST. daily delta ZIP 다운로드 및 파싱. 실패 시 최대 3회 재시도, 동기화 이력 저장 |
| REQ-B-003 | CVE 데이터 저장 | CVE ID, 설명, CVSS v3.1/v4.0 Score·Vector, 심각도, CWE, 참조 URL, 공개일, 수정일 저장 |
| REQ-B-004 | Rate Limit 없음 | GitHub git clone/pull 기반 → NVD API Rate Limit 완전 불필요. API Key 설정 항목 없음 |

#### Service C 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-C-001 | OSV.dev QueryBatch 취약점 매핑 | 라이브러리 목록 → PURL 생성 → OSV.dev QueryBatch API (최대 1,000개/요청). OSV ID → CVE ID 매핑 |
| REQ-C-002 | CVSS 보강 | CVE List V5 내장 CVSS (우선) → OSV.dev severity → None (fallback) |
| REQ-C-003 | 취약점 도출 트리거 | Service A 신규 라이브러리 저장 완료 시, Service B CVE 업데이트 완료 시, 관리자 수동 실행 시 |
| REQ-C-004 | LLM 조치법 생성 | CVE 정보 + 라이브러리 정보를 Service D로 전달. 동일 CVE 조치법 캐싱 |
| REQ-C-005 | 취약점 결과 저장 | 프로젝트-라이브러리-CVE 연관 정보, 분석 시점, LLM 조치법, 취약점 상태 (초기값: 검출됨) |

#### Service D 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-D-001 | 다중 LLM 지원 | OpenAI (GPT-4o, GPT-4o-mini), Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku). 플러그인 구조 |
| REQ-D-002 | 취약점 조치법 생성 API | 입력: CVE ID, 설명, CVSS Score, 영향 받는 라이브러리. 출력: 마크다운 형식 조치법 |
| REQ-D-003 | 응답 캐싱 | CVE ID 기준 캐싱, TTL 기본 7일 |
| REQ-D-004 | API Key 관리 연동 | Service E를 통해 활성 LLM 제공자 및 Key 동적 로드 |

#### Service E 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-E-001 | 프로젝트 관리 | 프로젝트 CRUD, 형상관리 Config, 역할 기반 접근 권한, 분석 실행 관리 |
| REQ-E-002 | API Key 관리 | LLM API Key, GitHub/GitLab Token CRUD (Key 값 마스킹 처리) |
| REQ-E-003 | 취약점 관리 | 프로젝트별 취약점 조회, 상태/담당자/예정일 관리, LLM+관리자 조치법 통합 표시, 승인/반려 |
| REQ-E-004 | CVE 데이터 관리 | CVE 독립 조회, 검색/필터, CVE 단위 조치법 등록/관리, CVE-프로젝트 역방향 연관 조회 |
| REQ-E-005 | 컨테이너 이미지 관리 | 이미지 CRUD, 스캔 실행, 스캔 결과/이력 조회 |
| REQ-E-006 | 긴급 Push 알림 관리 | 알림 작성/발송, 발송 대상 선택, 이력 조회, 수신 확인 처리, 미확인 배지 표시 |
| REQ-E-007 | 레지스트리 마스터 관리 | 전체 레지스트리 마스터 CRUD (관리 파트 전용). 유형별 폼 동적 전환, 연결 테스트 |
| REQ-E-008 | 파트별 레지스트리 환경 설정 | 파트별 레지스트리 환경 설정 CRUD (관리 파트 전용). 파트-레지스트리 연결, 우선순위 지정, 연결 테스트 |

#### Service F 요구사항

| 요구사항 ID | 기능명 | 설명 |
|-----------|--------|------|
| REQ-F-001 | 컨테이너 이미지 스캔 | Trivy CLI 기반 스캔 (subprocess). Base Image + Application Docker Image 통합 스캔 |
| REQ-F-002 | 레지스트리 마스터 관리 | Docker Hub, ghcr.io, GitLab Registry, Harbor, Nexus Pro, AWS ECR, Generic 7종 지원. 인증 정보 AES-256 암호화 저장 |
| REQ-F-003 | 파트별 레지스트리 환경 설정 | 파트(AP 파트)별로 사용하는 레지스트리를 독립적으로 설정. 하나의 파트가 여러 레지스트리를 우선순위 순으로 등록 가능 |
| REQ-F-004 | 파트 기반 레지스트리 자동 해소 | 스캔 실행 시 이미지가 귀속된 파트의 레지스트리 환경 설정을 자동 조회하여 인증 정보 주입 |
| REQ-F-005 | 자동 등록 연동 | Service A Dockerfile FROM 절 파싱 시 Base Image 자동 등록 API 수신 및 초기 스캔 실행 |
| REQ-F-006 | 스케줄 스캔 | 등록된 이미지 주기적 재스캔 (APScheduler, 기본 주 1회). 스캔 이력 저장 |
| REQ-F-007 | 레지스트리 연결 테스트 | 등록된 레지스트리 및 파트-레지스트리 환경에 대한 연결 테스트 API (Trivy 인증 검증) |

### 4.2 비기능 요구사항

| 항목 | 목표 |
|------|------|
| CVE 초기 전체 수집 | 24시간 이내 완료 (약 25만+ CVE) |
| 취약점 도출 분석 | 프로젝트당 5분 이내 |
| 컨테이너 이미지 스캔 | 이미지당 10분 이내 |
| 관리자 UI 페이지 로딩 | 3초 이내 |
| API Key / 레지스트리 인증 저장 | AES-256 또는 Fernet 암호화 필수 |
| JWT 인증 | 관리자 UI 접근 시 필수 (모든 페이지) |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 가능 구조 |
| 기동 방식 | Docker Compose 단일 명령으로 전체 서비스 기동 |
| 로그 | JSON 형식 구조화 로그, 각 서비스 `/health` 헬스체크 엔드포인트 |

---

## 5. 데이터베이스 설계

### 5.1 DB 전략

| 환경 | DB | 비고 |
|------|-----|------|
| 개발 / 로컬 | SQLite | 파일 기반, 설치 불필요 |
| 운영 | PostgreSQL | Docker 컨테이너 또는 외부 RDS |

ORM: SQLAlchemy 2.x — 동일 코드로 SQLite ↔ PostgreSQL 전환 가능

### 5.2 전체 테이블 구조

```
[프로젝트 관련]
projects                  - 등록된 형상관리 프로젝트 목록
project_repositories      - 프로젝트별 저장소 정보 (GitHub/GitLab URL 등)
project_snapshots         - 형상 변경 시점별 스냅샷 이력

[라이브러리 관련]
libraries                 - 수집된 라이브러리 마스터 정보
project_libraries         - 프로젝트-라이브러리 매핑 (스냅샷별, is_direct 포함)
library_dependencies      - 라이브러리 계층 관계 (Adjacency List)
library_hash_keys         - 라이브러리 해시키 정보

[CVE 취약점 관련]
cve_entries               - CVE 기본 정보 (ID, 설명, CVSS Score) — CVE List V5 기반
cve_admin_notes           - CVE 단위 관리자 조치법 (프로젝트 무관 독립 관리)
cve_sync_history          - CVE List V5 동기화 이력

[취약점 도출 관련]
vulnerability_results     - 도출된 취약점 결과 (OSV.dev QueryBatch 기반)
vulnerability_llm_advice  - LLM이 생성한 조치법
vulnerability_admin_notes - 관리자가 등록한 조치법 (프로젝트 취약점 기반)
vulnerability_actions     - 취약점 조치 일정/상태 관리

[컨테이너 이미지 관련]
image_registries          - 컨테이너 레지스트리 마스터 (유형별 인증 정보 AES-256 암호화)
part_registry_envs        - 파트-레지스트리 환경 연결 (파트별 사용 레지스트리 + 우선순위)
container_images          - 등록된 컨테이너 이미지 목록 (파트 귀속 포함)
image_scan_history        - 이미지 스캔 이력 (시작/완료/실패, 취약점 수)
image_vulnerabilities     - 이미지 스캔 취약점 결과

[알림 관련]
push_notifications        - 긴급 Push 알림 발송 기록
notification_reads        - 알림 수신 확인 기록 (사용자별 읽음/확인 처리)

[공통 관련]
api_keys                  - API Key 통합 관리 (암호화 저장)
users                     - 사용자 정보
user_roles                - 사용자 권한 관리 (AP / 거버닝 / 관리 파트)
audit_logs                - 시스템 감사 로그
```

### 5.3 주요 테이블 정의

#### `image_registries` (레지스트리 마스터)

```python
ImageRegistry:
    id: int
    name: str                   # 레지스트리 표시명 (예: "운영 Nexus", "Docker Hub 공용")
    type: str                   # dockerhub / ghcr / gitlab / harbor / nexus / ecr / generic
    registry_url: str           # 레지스트리 URL (Harbor/Nexus/Generic의 경우)
                                # 예: "nexus.mycompany.com:8443", "harbor.internal/project"
    username: str               # 인증 사용자명 (ECR은 AWS Access Key ID)
    password_encrypted: str     # AES-256 암호화된 패스워드/토큰/Secret Key
    extra_config: str           # JSON — 유형별 추가 설정
                                # ECR: {"aws_region": "ap-northeast-2"}
                                # Nexus: {"repo_name": "docker-hosted"}
                                # Generic: {"insecure": true}
    is_active: bool
    description: str            # 레지스트리 설명 메모
    created_by: int             # 등록자 (관리 파트 사용자 ID)
    created_at: datetime
    updated_at: datetime
```

#### `part_registry_envs` (파트-레지스트리 환경 연결) — 신규

```python
PartRegistryEnv:
    id: int
    part_id: int                # 귀속 파트 ID (AP 파트 단위)
    registry_id: int            # 연결 레지스트리 마스터 ID
    priority: int               # 우선순위 (낮을수록 먼저 시도, 기본 1)
                                # 동일 파트에 여러 레지스트리 설정 가능
    image_name_pattern: str     # 이미지명 패턴 (빈 값 = 전체 적용)
                                # 예: "nexus.mycompany.com/*" → Nexus 레지스트리 사용
                                #     "docker.io/*" → Docker Hub 레지스트리 사용
    is_active: bool
    memo: str                   # 설정 메모 (선택)
    created_by: int
    created_at: datetime
    updated_at: datetime
```

#### `container_images` (파트 귀속 추가)

```python
ContainerImage:
    id: int
    part_id: int               # 귀속 파트 ID — 레지스트리 환경 해소에 사용
    registry_id: int           # 직접 지정 레지스트리 ID (None = 파트 환경 설정 자동 해소)
    image_name: str            # 이미지명 (예: ubuntu, nexus.mycompany.com/myapp/backend)
    tag: str                   # 이미지 태그 (예: 22.04, latest)
    full_ref: str              # 전체 이미지 참조 (예: docker.io/ubuntu:22.04)
    source_type: str           # manual / auto (Dockerfile FROM 자동 등록)
    source_project_id: int     # 자동 등록 시 소스 프로젝트 ID
    last_scanned_at: datetime
    created_at: datetime
```

#### `image_scan_history`

```python
ImageScanHistory:
    id: int
    image_id: int
    trivy_version: str         # 스캔에 사용된 Trivy 버전
    scan_started_at: datetime
    scan_completed_at: datetime
    status: str                # running / success / failed
    total_vulnerabilities: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    raw_result_json: str       # Trivy JSON 결과 원본
```

#### `image_vulnerabilities`

```python
ImageVulnerability:
    id: int
    scan_id: int               # 연관 스캔 이력 ID
    image_id: int
    cve_id: str                # CVE ID
    package_name: str          # 취약한 패키지명
    installed_version: str     # 현재 설치된 버전
    fixed_version: str         # 수정된 버전 (없으면 None)
    severity: str              # CRITICAL / HIGH / MEDIUM / LOW / UNKNOWN
    target: str                # 스캔 대상 (OS / 패키지 유형)
```

#### `push_notifications`

```python
PushNotification:
    id: int
    title: str                 # 알림 제목
    content: str               # 알림 내용 (마크다운)
    sender_id: int             # 발송자 (거버닝 파트 사용자)
    target_type: str           # all / part / user (발송 대상 유형)
    target_ids: str            # JSON 배열 (파트명 또는 사용자 ID 목록)
    priority: str              # urgent / normal
    created_at: datetime
    sent_at: datetime
```

#### `notification_reads`

```python
NotificationRead:
    id: int
    notification_id: int       # 연관 알림 ID
    user_id: int               # 수신 사용자 ID
    read_at: datetime          # 읽은 시각 (NULL = 미확인)
    acknowledged_at: datetime  # 확인 처리 시각 (NULL = 미처리)
```

---

## 6. 보안 설계

| 항목 | 구현 내용 |
|------|---------|
| API 인증 | JWT 토큰 기반 인증 (Service E 로그인, 모든 페이지 접근 시 필수) |
| API Key 저장 | AES-256 또는 Fernet 암호화 저장 (DB에 평문 저장 금지) |
| 레지스트리 인증 저장 | AES-256 암호화 저장 |
| 서비스 간 통신 | 내부 Docker 네트워크 (vnd-internal) 격리, 외부 노출 최소화 |
| Webhook 검증 | GitHub/GitLab Webhook Secret HMAC-SHA256 서명 검증 |
| 역할 기반 접근 제어 | AP / 거버닝 / 관리 파트 권한 분리 (JWT claim 기반) |
| 감사 로그 | 주요 작업 (등록/수정/삭제/분석 실행/알림 발송) JSON 로그 저장 |
| HTTPS | 운영 환경 TLS/SSL 적용 |

---

## 7. 역할별 권한 체계

### 7.1 AP 파트 (개발팀 담당자)

본인 파트에 속한 프로젝트에 한하여 취약점 현황 확인 및 조치 수행이 가능합니다.

| 기능 영역 | 기능 | 권한 |
|----------|------|------|
| **대시보드** | 본인 파트 범위 취약점 현황 대시보드 | ✅ 허용 |
| **프로젝트** | 본인 파트 프로젝트 목록/상세 조회 | ✅ 허용 |
| **프로젝트** | 의존성 수집·취약점 분석 수동 실행 (본인 파트) | ✅ 허용 |
| **프로젝트** | 프로젝트 등록/수정/삭제 | ❌ 불가 (관리 파트 전용) |
| **라이브러리** | 라이브러리 목록 조회 및 엑셀 다운로드 | ✅ 허용 |
| **취약점** | 본인 파트 취약점 목록/상세 조회 | ✅ 허용 |
| **취약점** | 담당자 지정, 조치 상태 변경, 조치 예정일 설정 | ✅ 허용 |
| **취약점** | 관리자 조치법 등록/수정 | ✅ 허용 |
| **취약점** | 관리자 조치법 삭제 | ❌ 불가 (관리 파트 전용) |
| **취약점** | LLM 조치법 생성 요청 | ❌ 불가 (거버닝/관리 파트) |
| **CVE** | CVE 목록/상세 조회 | ✅ 허용 (읽기 전용) |
| **CVE** | CVE 관리자 조치법 등록/수정/삭제 | ❌ 불가 |
| **이미지** | 본인 파트 이미지 취약점 조회 | ✅ 허용 |
| **이미지** | 이미지 스캔 실행 | ❌ 불가 (거버닝/관리 파트) |
| **레지스트리** | 레지스트리 마스터 조회 (읽기 전용) | ✅ 허용 |
| **레지스트리** | 레지스트리 마스터 등록/수정/삭제 | ❌ 불가 (관리 파트 전용) |
| **레지스트리** | 본인 파트 레지스트리 환경 설정 조회 | ✅ 허용 |
| **레지스트리** | 파트-레지스트리 환경 설정 등록/수정/삭제 | ❌ 불가 (관리 파트 전용) |
| **알림** | 긴급 Push 알림 수신 및 확인 처리 | ✅ 허용 |
| **알림** | 긴급 Push 알림 발송 | ❌ 불가 |
| **시스템** | 사용자/API Key/시스템 설정 관리 | ❌ 불가 |

### 7.2 거버닝 파트 (보안 담당자)

전체 시스템 취약점 현황 모니터링, 조치 승인/반려, 긴급 알림 발송 권한을 가집니다.

| 기능 영역 | 기능 | 권한 |
|----------|------|------|
| **대시보드** | 전체 취약점 현황 대시보드 | ✅ 허용 |
| **프로젝트** | 전체 프로젝트 목록/상세 조회 및 수동 분석 실행 | ✅ 허용 |
| **프로젝트** | 프로젝트 등록/수정/삭제 | ❌ 불가 (관리 파트 전용) |
| **라이브러리** | 전체 라이브러리 목록 조회 및 엑셀 다운로드 | ✅ 허용 |
| **취약점** | 전체 취약점 목록/상세 조회, 담당자 지정, 상태 변경 | ✅ 허용 |
| **취약점** | LLM 조치법 생성 요청 | ✅ 허용 |
| **취약점** | AP 조치 진행상황 승인/반려 의견 등록 | ✅ 허용 |
| **취약점** | 관리자 조치법 삭제 | ❌ 불가 (관리 파트 전용) |
| **CVE** | CVE 목록/상세 조회, 관리자 조치법 등록/수정 | ✅ 허용 |
| **CVE** | CVE 동기화 수동 실행 | ✅ 허용 |
| **이미지** | 전체 이미지 취약점 조회 및 스캔 실행 | ✅ 허용 |
| **레지스트리** | 레지스트리 마스터 조회 | ✅ 허용 |
| **레지스트리** | 파트별 레지스트리 환경 설정 조회 (전체 파트) | ✅ 허용 |
| **레지스트리** | 레지스트리 마스터/환경 설정 등록/수정/삭제 | ❌ 불가 (관리 파트 전용) |
| **알림** | 긴급 Push 알림 발송 (전체/특정 파트/특정 사용자) | ✅ 허용 |
| **알림** | 알림 발송 이력 및 수신 확인 현황 조회 | ✅ 허용 |
| **시스템** | 사용자/API Key/시스템 설정 관리 | ❌ 불가 |

### 7.3 관리 파트 (시스템 관리자)

거버닝 파트의 모든 권한을 포함하며, 아래 전용 기능을 추가로 보유합니다.

| 기능 영역 | 기능 (관리 파트 전용) |
|----------|-------------------|
| **사용자** | 사용자 등록/수정/삭제/역할 지정 (CRUD) |
| **프로젝트** | 프로젝트 등록/수정/삭제 |
| **API Key** | LLM API Key 등록/수정/삭제 |
| **API Key** | GitHub/GitLab Token 등록/수정/삭제 |
| **레지스트리** | 레지스트리 마스터 등록/수정/삭제 (7종 전체) |
| **레지스트리** | 파트-레지스트리 환경 설정 등록/수정/삭제 |
| **레지스트리** | 파트별 이미지 접근 경로 우선순위 설정 |
| **CVE** | CVE List V5 동기화 실행 |
| **조치법** | 관리자 조치법 삭제 (취약점 + CVE 단위 모두) |
| **감사 로그** | 시스템 전체 감사 로그 조회 |
| **시스템 파라미터** | 스케줄 주기, 스캔 설정 등 시스템 파라미터 설정 |

---

## 8. 긴급 Push 알림 기능 설계

거버닝 파트가 긴급 취약점 발견 등 중요 상황 발생 시 AP 파트 담당자에게 즉시 Push 알림을 발송하고, AP 파트는 알림을 수신하여 확인 처리하는 기능입니다.

### 8.1 발송 흐름

| 단계 | 내용 |
|------|------|
| 1. 알림 작성 | 거버닝 파트가 알림 발송 화면에서 제목, 내용(마크다운), 발송 대상(전체/파트/사용자), 우선순위 설정 |
| 2. DB 저장 | `push_notifications` 테이블 INSERT (sender_id, target_type, target_ids, priority, sent_at) |
| 3. 수신 레코드 생성 | 대상 사용자별 `notification_reads` 레코드 생성 (read_at = NULL, acknowledged_at = NULL) |
| 4. 배지 표시 | AP 파트 사용자 로그인/페이지 접속 시 미확인 알림 수 조회 → AdminLTE 헤더 배지 표시 |
| 5. 읽음 처리 | AP 파트 사용자 알림 클릭 → `notification_reads.read_at` 업데이트, 마크다운 내용 표시 |
| 6. 확인 완료 | AP 파트 확인 완료 처리 → `notification_reads.acknowledged_at` 업데이트 |
| 7. 현황 조회 | 거버닝 파트가 알림별 전체 수신자 수 / 읽음 수 / 확인 완료 수 통계 조회 |

### 8.2 알림 API 목록

| Method | Path | 설명 | 접근 권한 |
|--------|------|------|----------|
| POST | /api/v1/notifications | 알림 발송 | 거버닝/관리 파트 |
| GET | /api/v1/notifications | 발송 이력 목록 | 거버닝/관리 파트 |
| GET | /api/v1/notifications/{id} | 알림 상세 + 수신 현황 | 거버닝/관리 파트 |
| GET | /api/v1/notifications/my | 내 수신 알림 목록 | 전체 사용자 |
| GET | /api/v1/notifications/my/unread-count | 미확인 알림 수 | 전체 사용자 |
| PATCH | /api/v1/notifications/{id}/read | 읽음 처리 | 전체 사용자 |
| PATCH | /api/v1/notifications/{id}/acknowledge | 확인 완료 처리 | AP 파트 |

### 8.3 UI 구성

**알림 발송 화면 (`/notifications/new`)** — 거버닝/관리 파트만 접근
- 제목 입력
- 내용 입력 (마크다운 에디터 + 미리보기)
- 발송 대상 선택 (전체 / AP 파트 선택 / 개별 사용자 선택)
- 우선순위 선택 (긴급 / 일반)
- 발송 버튼

**알림 이력 화면 (`/notifications`)** — 거버닝/관리 파트만 접근
- 발송한 알림 목록 (DataTables)
- 알림별 전체 수신자 수 / 읽음 수 / 확인 완료 수 표시
- 상세 클릭 시 수신자별 읽음/확인 현황 표시

**내 알림 수신함 (`/notifications/my`)** — 전체 사용자 접근
- 수신된 알림 목록 (읽음/미읽음 상태 표시)
- 확인 완료 처리 버튼

**헤더 알림 배지** — AdminLTE 기본 알림 아이콘 활용
- 미확인 알림 건수 실시간 표시 (페이지 접속 시 조회)
- 클릭 시 알림 목록 드롭다운 표시

---

---

## 9. 파트별 레지스트리 환경 설정 설계

파트(AP 파트)별로 사용하는 컨테이너 이미지 저장소(레지스트리)가 상이할 수 있습니다. 예를 들어 특정 파트는 Docker Hub의 공개 이미지를 사용하고, 다른 파트는 사내 Nexus Repository Pro에 올려둔 인증된 이미지를 사용하는 구조입니다. 이를 지원하기 위해 레지스트리를 마스터로 등록한 후 파트별로 연결하는 2단계 설계를 채택합니다.

### 9.1 설계 구조

```
[레지스트리 마스터 관리]   (관리 파트 전용)
  image_registries
    ├── id=1  name="Docker Hub 공용"   type=dockerhub
    ├── id=2  name="운영 Nexus Pro"    type=nexus   url=nexus.mycompany.com:8443
    ├── id=3  name="Harbor 개발"       type=harbor   url=harbor.internal/dev
    └── id=4  name="AWS ECR 운영"      type=ecr     region=ap-northeast-2

[파트-레지스트리 환경 연결]   (관리 파트 전용)
  part_registry_envs
    ├── part_id=AP파트A  registry_id=1  priority=1  pattern="docker.io/*"
    ├── part_id=AP파트A  registry_id=2  priority=2  pattern="nexus.mycompany.com/*"
    ├── part_id=AP파트B  registry_id=2  priority=1  pattern="*"  (전체 Nexus로)
    └── part_id=AP파트C  registry_id=4  priority=1  pattern="*.amazonaws.com/*"

[스캔 실행 시 자동 해소]
  container_images.part_id → part_registry_envs 조회
  → full_ref 패턴 매칭 → 우선순위대로 레지스트리 선택
  → image_registries 인증 복호화 → Trivy 환경변수 주입 → 스캔 실행
```

### 9.2 Admin UI 화면 상세 설계

#### 화면 1 — 레지스트리 마스터 관리 (`/registries`)

**목적**: 시스템 전체에서 사용할 레지스트리를 중앙에서 등록·관리. 관리 파트 전용.

**목록 화면 구성 (`/registries`)**

| 컬럼 | 설명 |
|------|------|
| 표시명 | 레지스트리 식별 이름 |
| 유형 | Docker Hub / Nexus Pro / Harbor / ECR / GitLab / ghcr / Generic |
| URL / 호스트 | 레지스트리 접근 주소 |
| 사용자명 | 인증 계정 (마스킹) |
| 연결된 파트 수 | 이 레지스트리를 사용하는 파트 수 |
| 상태 | 활성 / 비활성 |
| 최종 테스트 | 마지막 연결 테스트 시각 및 결과 |
| 액션 | 수정 / 삭제 / 연결 테스트 |

**등록/수정 폼 (`/registries/new`, `/registries/{id}/edit`)**

유형 선택에 따라 입력 필드가 동적으로 변경됩니다.

| 필드 | dockerhub | ghcr | gitlab | harbor | nexus | ecr | generic |
|------|-----------|------|--------|--------|-------|-----|---------|
| 표시명 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 레지스트리 URL | — | — | — | ✅ | ✅ | — | ✅ |
| 사용자명 | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ (선택) |
| 패스워드/토큰 | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ (선택) |
| AWS Access Key | — | — | — | — | — | ✅ | — |
| AWS Secret Key | — | — | — | — | — | ✅ | — |
| AWS Region | — | — | — | — | — | ✅ | — |
| Nexus 레포 이름 | — | — | — | — | ✅ | — | — |
| TLS 검증 무시 | — | — | — | ✅ (선택) | ✅ (선택) | — | ✅ (선택) |
| 설명 메모 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

**연결 테스트 결과 표시**

```
✅ 연결 성공  [Docker Hub] docker.io
   응답 시간: 320ms   |   테스트 시각: 2026-02-24 14:30:00

❌ 연결 실패  [Nexus Pro] nexus.mycompany.com:8443
   오류: connection refused (포트 확인 필요)
   테스트 시각: 2026-02-24 14:30:05
```

---

#### 화면 2 — 파트별 레지스트리 환경 설정 (`/registry-envs`)

**목적**: 파트별로 이미지를 가져올 레지스트리를 매핑. 패턴 기반 우선순위로 다수의 레지스트리를 혼합 운용 가능. 관리 파트 전용.

**전체 환경 목록 화면 (`/registry-envs`)**

| 컬럼 | 설명 |
|------|------|
| 파트명 | AP 파트 이름 |
| 레지스트리 수 | 연결된 레지스트리 수 |
| 주 레지스트리 | 우선순위 1번 레지스트리 표시명 및 유형 |
| 마지막 수정일 | |
| 액션 | 설정 보기/편집 |

**파트 환경 상세 화면 (`/registry-envs/parts/{part_id}`)**

해당 파트에 연결된 레지스트리 환경 설정을 우선순위 순으로 표시합니다.

```
파트: AP파트A (개발팀)
─────────────────────────────────────────────────────────────────
 순위  레지스트리          유형         이미지 패턴          상태
─────────────────────────────────────────────────────────────────
  1   Docker Hub 공용     dockerhub    docker.io/*          활성
  2   운영 Nexus Pro      nexus        nexus.mycompany.com/*  활성
  3   Harbor 개발         harbor       harbor.internal/*    비활성
─────────────────────────────────────────────────────────────────
[+ 레지스트리 추가]  [순위 재정렬]
```

**파트-레지스트리 연결 추가/수정 폼**

| 필드 | 설명 |
|------|------|
| 파트 선택 | 드롭다운 (AP 파트 목록) |
| 레지스트리 선택 | 드롭다운 (image_registries 마스터 목록 — 표시명 + 유형 태그) |
| 이미지명 패턴 | 텍스트 입력 (빈 값 = 전체 적용). 예: `nexus.mycompany.com/*`, `*.mycompany.com/*` |
| 우선순위 | 숫자 입력 (1이 최우선. 동일 파트 내 중복 불가) |
| 활성 여부 | 토글 |
| 메모 | 선택 입력 |
| [연결 테스트] | 버튼 클릭 시 해당 레지스트리 연결 즉시 테스트 |

**이미지명 패턴 동작 예시**

| 이미지 full_ref | 매칭 패턴 | 선택 레지스트리 |
|----------------|---------|--------------|
| `docker.io/ubuntu:22.04` | `docker.io/*` | Docker Hub 공용 |
| `nexus.mycompany.com:8443/myapp/backend:1.0` | `nexus.mycompany.com/*` | 운영 Nexus Pro |
| `harbor.internal/dev/service:latest` | `harbor.internal/*` | Harbor 개발 |
| `python:3.12-slim` (prefix 없음) | `*` (전체 패턴) | 우선순위 최저 기본 |

### 9.3 Service F 레지스트리 자동 해소 로직

```
[스캔 실행 요청: image_id = 42]

1. container_images 조회
   → image_id=42, full_ref="nexus.mycompany.com:8443/myapp/api:2.1", part_id=3

2. registry_id가 직접 지정되어 있는가?
   → YES: 해당 registry_id의 image_registries 로드
   → NO: part_registry_envs에서 part_id=3 전체 조회 (priority ASC)

3. (NO 경우) 이미지명 패턴 매칭
   part_registry_envs (part_id=3, is_active=True, priority ASC):
     priority=1: pattern="nexus.mycompany.com/*"  ← full_ref 매칭 → ✅ 선택
     priority=2: pattern="docker.io/*"             ← 매칭 안 됨
     priority=3: pattern="*"                       ← fallback

4. 선택된 registry_id=2 (운영 Nexus Pro) → image_registries 조회
   → type=nexus, registry_url="nexus.mycompany.com:8443"
   → username 복호화, password 복호화 (AES-256)

5. Trivy CLI 실행
   → TRIVY_USERNAME, TRIVY_PASSWORD 환경변수 설정
   → --insecure 옵션 (extra_config.insecure=true인 경우)
   → trivy image --format json nexus.mycompany.com:8443/myapp/api:2.1

6. 결과 파싱 → image_vulnerabilities 저장
   → 사용된 레지스트리 정보 image_scan_history에 기록
```

### 9.4 레지스트리 유형별 Trivy 환경 설정

| 레지스트리 유형 | Trivy 설정 방식 | 비고 |
|--------------|--------------|------|
| `dockerhub` | `TRIVY_USERNAME` + `TRIVY_PASSWORD` | docker.io 기본 prefix 자동 처리 |
| `ghcr` | `TRIVY_USERNAME=<user>` + `TRIVY_PASSWORD=<PAT>` | ghcr.io prefix |
| `gitlab` | `TRIVY_USERNAME=<user>` + `TRIVY_PASSWORD=<PAT>` | registry.gitlab.com prefix |
| `harbor` | `TRIVY_USERNAME` + `TRIVY_PASSWORD` + `--insecure` (선택) | 커스텀 URL + 포트 |
| `nexus` | `TRIVY_USERNAME` + `TRIVY_PASSWORD` + `--insecure` (선택) | Docker hosted/proxy 레포 URL |
| `ecr` | `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` + `AWS_DEFAULT_REGION` | Trivy가 ECR 자동 인증 |
| `generic` | `TRIVY_USERNAME` + `TRIVY_PASSWORD` (선택) + `--insecure` (선택) | 자체 Docker 호환 레지스트리 |

---

## 10. 전이 의존성 수집 설계

### 9.1 deps.dev API 활용

deps.dev API를 통해 직접 선언된 의존성에서 출발하여 최대 5단계까지 전이 의존성을 재귀적으로 수집합니다.

- 인증 불필요 (공개 API)
- Rate limit: 100 req/s

```
GET https://api.deps.dev/v3/systems/{system}/packages/{package}/versions/{version}/dependencies

예시:
- Maven:    GET .../MAVEN/packages/org.springframework.boot%3Aspring-boot-starter-web/versions/3.2.0/dependencies
- npm:      GET .../NPM/packages/%40react%2Fcore/versions/18.2.0/dependencies
- PyPI:     GET .../PYPI/packages/requests/versions/2.31.0/dependencies
- NuGet:    GET .../NUGET/packages/Microsoft.AspNetCore.App/versions/8.0.0/dependencies
- Go:       GET .../GO/packages/github.com%2Fjin-guo%2Fgin/versions/v1.9.1/dependencies
- RubyGems: GET .../RUBYGEMS/packages/rails/versions/7.1.0/dependencies
```

### 9.2 ecosystem → deps.dev system 매핑

```python
ECOSYSTEM_TO_DEPS_DEV = {
    "maven":  "MAVEN",
    "gradle": "MAVEN",   # Gradle 의존성은 Maven Central에서 해소
    "npm":    "NPM",
    "pypi":   "PYPI",
    "go":     "GO",
    "gem":    "RUBYGEMS",
    "nuget":  "NUGET",
}
```

### 9.3 수집 흐름

```
1. 파일 파싱 (직접 의존성, ecosystem 정확한 값 저장)
   └─ gradle/maven 구분, ext{} 변수 치환, BOM 해소

2. deps.dev API 재귀 수집
   └─ 직접 의존성 목록 → 병렬 API 호출 (asyncio.gather)
   └─ 각 응답에서 children 재귀 탐색
   └─ max_depth=5 / in-memory seen_set으로 중복/순환 차단

3. DB 저장
   └─ libraries: 고유 라이브러리 (name + version + ecosystem)
   └─ project_libraries: 직접 의존성 (is_direct=True)
   └─ library_dependencies: 전체 계층 관계 (parent→child, Adjacency List)
```

---

## 11. 배포 구조

### 10.1 Docker Compose 서비스 구성

```yaml
version: '3.9'
services:
  vnd-collector:       # Service A - 포트 8001
  vnd-cve-sync:        # Service B - 포트 8002
  vnd-analyzer:        # Service C - 포트 8003
  vnd-llm-agent:       # Service D - 포트 8004
  vnd-admin:           # Service E - 포트 8080 (단일 포트, SSR)
  vnd-image-scanner:   # Service F - 포트 8005

volumes:
  vnd-db-data:         # SQLite DB 파일 공유 볼륨
  vnd-cve-data:        # CVE List V5 git clone 데이터 (/data/cvelistV5)

networks:
  vnd-internal:        # 서비스 간 내부 통신
```

### 10.2 환경변수 설정 (`.env.example`)

```dotenv
# DB 설정
DATABASE_URL=sqlite:///./vnd.db

# 서비스 포트
SERVICE_A_PORT=8001
SERVICE_B_PORT=8002
SERVICE_C_PORT=8003
SERVICE_D_PORT=8004
SERVICE_E_PORT=8080
SERVICE_F_PORT=8005

# 서비스 간 통신 URL
SERVICE_A_URL=http://vnd-collector:8001
SERVICE_B_URL=http://vnd-cve-sync:8002
SERVICE_C_URL=http://vnd-analyzer:8003
SERVICE_D_URL=http://vnd-llm-agent:8004
SERVICE_F_URL=http://vnd-image-scanner:8005

# 보안
SECRET_KEY=your-secret-key-here
ENCRYPTION_KEY=your-encryption-key-here

# LLM API (선택)
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# GitHub/GitLab (선택)
GITHUB_TOKEN=
GITLAB_TOKEN=

# CVE List V5 설정
CVE_LIST_V5_REPO_URL=https://github.com/CVEProject/cvelistV5
CVE_LIST_V5_LOCAL_PATH=/data/cvelistV5
CVE_SYNC_SCHEDULE=0 2 * * *    # 매일 02:00

# OSV.dev 설정
OSV_API_URL=https://api.osv.dev/v1
OSV_BATCH_SIZE=1000

# Trivy 설정
TRIVY_PATH=/usr/local/bin/trivy
IMAGE_SCAN_SCHEDULE=0 3 * * 0   # 매주 일요일 03:00
```

### 10.3 전체 디렉토리 구조

```
vnd-check/
├── docs/
│   ├── architecture.md
│   ├── requirements.md
│   └── dev-plan.md                    # 본 문서
├── common/
│   ├── models/
│   │   └── library.py                 # LibraryDependency 포함
│   ├── schemas/
│   └── utils/
│       └── hash.py                    # generate_purl() gradle→maven 매핑 포함
├── service-a-collector/
├── service-b-cve-sync/
├── service-c-analyzer/
├── service-d-llm-agent/
├── service-e-admin/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── templates/                 # Jinja2 HTML 템플릿
│   │   │   ├── base.html              # AdminLTE 3 기본 레이아웃
│   │   │   ├── dashboard.html
│   │   │   ├── projects/
│   │   │   ├── vulnerabilities/
│   │   │   ├── cve/
│   │   │   ├── images/
│   │   │   └── notifications/
│   │   └── static/
│   │       ├── adminlte/              # AdminLTE 3 정적 파일
│   │       ├── plugins/               # DataTables, Chart.js, marked.js
│   │       └── custom/                # 커스텀 CSS/JS
│   └── Dockerfile
├── service-f-image-scanner/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/v1/
│   │   │   ├── images.py
│   │   │   ├── registries.py
│   │   │   └── scans.py
│   │   ├── services/
│   │   │   ├── trivy_service.py       # Trivy CLI subprocess 호출
│   │   │   ├── registry_service.py    # 레지스트리 인증 관리 (AES-256)
│   │   │   └── scheduler_service.py
│   │   └── models/
│   └── Dockerfile
├── docker-compose.yml
├── docker-compose.dev.yml
├── .env.example
└── README.md
```

---

## 12. 기술 스택 및 라이브러리 버전

### 11.1 공통 기술 스택

| 구분 | 기술 | 버전 |
|------|------|------|
| 언어 | Python | 3.12.x |
| Web Framework | FastAPI | 0.115.6 |
| ORM | SQLAlchemy | 2.0.37 |
| DB Migration | Alembic | 1.14.1 |
| HTTP Client | httpx | 0.28.1 |
| 스케줄러 | APScheduler | 3.10.4 |
| Git 연동 | GitPython | 3.1.44 |
| JWT | python-jose | 3.3.0 |
| 패스워드 해싱 | passlib | 1.7.4 |
| 암호화 | cryptography | 44.0.0 |
| 데이터 검증 | pydantic | 2.10.5 |
| ASGI 서버 | uvicorn | 0.34.0 |
| 환경변수 | python-dotenv | 1.0.1 |
| 버전 파싱 | packaging | 24.2 |
| TOML 파싱 | tomllib | (Python 표준 라이브러리) |
| OpenAI API | openai | 1.59.x |
| Anthropic API | anthropic | 0.42.x |
| 컨테이너 | Docker / Docker Compose | 최신 안정 버전 |

### 11.2 Service E (Admin UI) 기술 스택

| 구분 | 기술 | 버전 | 비고 |
|------|------|------|------|
| 템플릿 엔진 | Jinja2 | 3.x | FastAPI 통합 SSR |
| UI 프레임워크 | AdminLTE | 3.x | Bootstrap 5 기반 |
| 테이블 | DataTables | 최신 | 서버사이드 페이징 |
| 차트 | Chart.js | 최신 | 대시보드 차트 |
| 마크다운 렌더링 | marked.js | 최신 | LLM 조치법 렌더링 |

### 11.3 Service F (이미지 스캐너) 기술 스택

| 구분 | 기술 | 버전 |
|------|------|------|
| 스캐너 | Trivy CLI | 최신 안정 버전 |
| 암호화 | cryptography | 44.0.0 |
| subprocess 호출 | Python 표준 라이브러리 | — |

---

## 13. 개발 계획

### 12.1 개발 단계 및 일정

| 단계 | 내용 | 예상 기간 | 산출물 |
|------|------|-----------|--------|
| Phase 0 | 프로젝트 기반 구조 설정 | 1일 | 공통 모델, Alembic, docker-compose.yml |
| Phase 1 | Service A 구현 (형상관리 수집, 전이 의존성, Dockerfile 파서) | 4일 | vnd-collector 서비스 완성 |
| Phase 2 | Service B 구현 (CVE List V5 수집, 증분 동기화) | 3일 | vnd-cve-sync 서비스 완성 |
| Phase 3 | Service C 구현 (OSV.dev QueryBatch 매핑, CVSS 보강) | 3일 | vnd-analyzer 서비스 완성 |
| Phase 4 | Service D 구현 (LLM Agent, 다중 LLM, 캐싱) | 2일 | vnd-llm-agent 서비스 완성 |
| Phase 5 | Service E 구현 (AdminLTE 3 SSR, 이미지/알림 화면 포함) | 7일 | vnd-admin 서비스 완성 (전체 화면) |
| Phase 6 | Service F 구현 (Trivy 스캐너, 레지스트리 관리) | 3일 | vnd-image-scanner 서비스 완성 |
| Phase 7 | 통합 및 테스트 (서비스 간 연동, 역할 권한 검증) | 3일 | 전체 서비스 통합 기동 확인 |
| **합계** | | **약 26일** | |

### 12.2 Phase별 주요 Task

#### Phase 0 — 기반 구조 설정

- **TASK-0-001**: 전체 디렉토리 구조 생성 (`.gitignore`, `README.md` 초안)
- **TASK-0-002**: 공통 DB 모델 정의 (SQLAlchemy Base, 전체 24개 테이블 DDL, Alembic 설정)
- **TASK-0-003**: Docker Compose 기본 설정 (6개 서비스, 공유 볼륨, 내부 네트워크)
- **TASK-0-004**: `.env.example` 작성 (DB URL, 서비스 포트, CVE 수집 설정, Trivy 경로)

#### Phase 1 — Service A (형상관리 수집)

- **TASK-A-001**: FastAPI 프로젝트 구조 초기화
- **TASK-A-002**: 언어별 파서 구현 (python, nodejs, java maven/gradle, go, ruby, dotnet)
- **TASK-A-003**: Dockerfile 파서 구현 (FROM 절 파싱, 멀티스테이지 빌드 지원)
- **TASK-A-004**: deps.dev API 클라이언트 구현 (비동기 병렬, `max_depth=5`, `seen_set`)
- **TASK-A-005**: GitHub/GitLab 서비스 구현 (401/403 fallback 포함)
- **TASK-A-006**: Webhook 수신 (HMAC-SHA256 검증) 및 폴링 스케줄러
- **TASK-A-007**: REST API 엔드포인트 구현

#### Phase 2 — Service B (CVE 수집)

- **TASK-B-001**: FastAPI 프로젝트 구조 초기화
- **TASK-B-002**: CVE List V5 GitHub 클라이언트 구현 (git clone, delta ZIP 파싱)
- **TASK-B-003**: CVE JSON 구조 파싱 및 DB 저장 (CVSS v3.1/v4.0, CWE, 참조 URL)
- **TASK-B-004**: APScheduler 야간 증분 동기화 (02:00 KST, 재시도 3회)
- **TASK-B-005**: REST API 엔드포인트 구현

#### Phase 3 — Service C (취약점 도출)

- **TASK-C-001**: FastAPI 프로젝트 구조 초기화
- **TASK-C-002**: OSV.dev QueryBatch 클라이언트 구현 (1,000개 단위 배치)
- **TASK-C-003**: PURL 생성 유틸리티 구현 (ecosystem 매핑)
- **TASK-C-004**: CVSS 보강 로직 구현 (CVE List V5 → OSV severity → None)
- **TASK-C-005**: Service D 연동 (LLM 조치법 생성 호출)
- **TASK-C-006**: REST API 엔드포인트 구현 (조치 승인/반려 포함)

#### Phase 4 — Service D (LLM Agent)

- **TASK-D-001**: FastAPI 프로젝트 구조 초기화
- **TASK-D-002**: 다중 LLM 지원 구현 (OpenAI, Anthropic 플러그인 구조)
- **TASK-D-003**: CVE 기반 조치법 프롬프트 생성 및 캐싱 (TTL 7일)
- **TASK-D-004**: REST API 엔드포인트 구현

#### Phase 5 — Service E (Admin UI)

- **TASK-E-001**: FastAPI + Jinja2 + AdminLTE 3 기반 구조 설정 (`base.html`, 정적 파일)
- **TASK-E-002**: 로그인/JWT 인증, 역할 기반 접근 제어 미들웨어
- **TASK-E-003**: 대시보드 구현 (Chart.js 차트, 미확인 알림 배지)
- **TASK-E-004**: 프로젝트 관련 화면 (목록, 상세, 라이브러리 팝업, DataTables)
- **TASK-E-005**: 취약점 관련 화면 (목록, 상세, LLM/관리자 조치법, 조치 워크플로우)
- **TASK-E-006**: CVE 관련 화면 (목록, 상세, 동기화 현황)
- **TASK-E-007**: 컨테이너 이미지 화면 (목록, 상세, 스캔 결과, 이력)
- **TASK-E-008**: 긴급 Push 알림 화면 (발송, 이력, 수신함)
- **TASK-E-009**: 레지스트리 마스터 관리 화면 (목록, 유형별 동적 등록 폼, 연결 테스트)
- **TASK-E-010**: 파트별 레지스트리 환경 설정 화면 (파트 환경 목록, 파트 상세, 연결 추가/수정, 패턴 입력, 우선순위 재정렬)
- **TASK-E-011**: 사용자/API Key/감사 로그 관리 화면

#### Phase 6 — Service F (이미지 스캐너)

- **TASK-F-001**: FastAPI 프로젝트 구조 초기화 (Trivy CLI 설치 포함)
- **TASK-F-002**: Trivy CLI subprocess 연동 모듈 구현 (JSON 결과 파싱, 유형별 환경변수 분기)
- **TASK-F-003**: 레지스트리 마스터 관리 구현 (AES-256 암호화/복호화, 7종 레지스트리 유형별 extra_config)
- **TASK-F-004**: 파트-레지스트리 환경 설정 구현 (`part_registry_envs` CRUD, 우선순위 관리)
- **TASK-F-005**: 파트 기반 레지스트리 자동 해소 구현 (`registry_resolver.py` — 이미지명 패턴 매칭, 우선순위 순 fallback)
- **TASK-F-006**: Dockerfile 자동 등록 연동 및 초기 스캔 실행
- **TASK-F-007**: APScheduler 스케줄 재스캔 (기본 주 1회)
- **TASK-F-008**: REST API 엔드포인트 구현 (레지스트리 마스터 + 파트 환경 설정 포함)

#### Phase 7 — 통합 및 테스트

- **TASK-G-001**: Docker Compose 통합 — 전체 서비스 기동 확인
- **TASK-G-002**: 서비스 간 연동 테스트 (A→F 자동 등록, A→C 트리거, C→D 조치법)
- **TASK-G-003**: 역할별 권한 체계 검증 (AP / 거버닝 / 관리 파트 접근 제어)
- **TASK-G-004**: 파트별 레지스트리 환경 설정 E2E 테스트 (마스터 등록 → 파트 연결 → 이미지 스캔 자동 해소)
- **TASK-G-005**: 레지스트리 유형별 Trivy 연동 테스트 (Docker Hub, Nexus Pro, Harbor, ECR 각각 검증)
- **TASK-G-006**: 긴급 Push 알림 E2E 테스트 (발송 → 수신 → 확인 처리)
- **TASK-G-007**: 비기능 요구사항 검증 (응답 시간, 암호화, JWT 인증)

---

## 14. 향후 확장 고려사항

### 13.1 기능 확장

| 항목 | 설명 | 우선순위 |
|------|------|---------|
| 취약 노드 하이라이트 | Hierarchy View에서 CVE 발견 라이브러리 빨간색 표시 | 높음 |
| 역추적 API | `/libraries/{lib_id}/dependents` (취약 라이브러리 → 직접 의존성 경로) | 높음 |
| 이미지 스캔 비교 | 이전 스캔 대비 신규/해결된 취약점 diff 표시 | 중간 |
| 조치 예정일 알림 | 조치 예정일 초과 시 담당자 Push 알림 | 중간 |
| 보고서 기능 | 프로젝트별 취약점 현황 보고서 (PDF / Excel) | 중간 |
| 이메일 알림 | 신규 Critical/High 취약점 발견 시 이메일 알림 | 중간 |
| False Positive 관리 | 오탐 취약점 제외 처리 및 이력 관리 | 중간 |
| SBOM 출력 | CycloneDX 또는 SPDX 형식 SBOM 파일 생성/다운로드 | 낮음 |
| 조치 완료 2차 검증 | 거버닝 파트의 AP 조치 완료 2차 확인 기능 | 검토 중 |

### 13.2 아키텍처 확장

| 항목 | 설명 |
|------|------|
| 메시지 큐 도입 | 서비스 간 비동기 이벤트에 Redis / Kafka 도입 (현재: 단순 HTTP 콜백) |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 (ORM 전환 용이 구조로 설계) |
| 멀티 테넌시 | 조직/팀별 프로젝트 격리 |
| 스케일 아웃 | 각 서비스 독립 컨테이너 스케일링 |
| Microsoft Entra ID | SSO 인증 통합 (Azure AD 기반) |

### 13.3 보안 강화

| 항목 | 설명 |
|------|------|
| HTTPS | 운영 환경 TLS/SSL 적용 |
| API Rate Limiting | LLM API 호출 제한 관리 |
| 헬스체크 모니터링 | 각 서비스 `/health` 엔드포인트 모니터링 시스템 연동 |
| 이미지 레지스트리 MFA | 레지스트리 인증 다중 인증 지원 |

---

*본 문서는 VND-CHECK 시스템의 신규 개발 최종 계획서입니다.*  
*작성 기준일: 2026-02-24 | 아키텍처 버전: v1.1 (파트별 레지스트리 환경 설정 설계 추가)*