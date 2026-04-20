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

(파일 크기 제한으로 인해 계속...)
