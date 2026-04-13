# MSA 소스코드 취약점 분석 시스템 — 통합 개발 계획서

> 최종 통합 버전: v3.0  
> 최종 업데이트: 2026-02-23  
> 통합 기준 문서: architecture.md v1.0 / requirements.md v1.0 / dev-tasks.md v1.0 / transitive-dependency-design.md (2026-02-19 최종)

---

## 목차

1. [시스템 개요](#1-시스템-개요)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [서비스별 역할 정의](#3-서비스별-역할-정의)
4. [요구사항 정의](#4-요구사항-정의)
5. [데이터베이스 설계](#5-데이터베이스-설계)
6. [서비스 간 통신 설계](#6-서비스-간-통신-설계)
7. [보안 설계](#7-보안-설계)
8. [개발 Task 상세](#8-개발-task-상세)
9. [전이 의존성 수집 설계](#9-전이-의존성-수집-설계)
10. [배포 구조](#10-배포-구조)
11. [기술 스택 및 라이브러리 버전](#11-기술-스택-및-라이브러리-버전)
12. [개발 우선순위 및 일정](#12-개발-우선순위-및-일정)
13. [구현 이력](#13-구현-이력)
14. [향후 확장 고려사항](#14-향후-확장-고려사항)

---

## 1. 시스템 개요

### 1.1 목적

다양한 소프트웨어 프로젝트의 형상관리 저장소(GitHub / GitLab)를 자동으로 분석하여 사용 중인 라이브러리의 보안 취약점을 식별하고, LLM을 활용한 조치법을 제공하는 MSA 기반 통합 취약점 관리 시스템.

### 1.2 이해관계자

| 역할 | 설명 |
|------|------|
| **시스템 관리자** | 전체 시스템 설정 및 관리 |
| **보안 담당자** | 취약점 분석 결과 검토 및 조치 관리 |
| **개발팀 담당자** | 자신의 프로젝트 취약점 현황 확인 |

### 1.3 개발 원칙

- Python 3.12 사용, 모든 라이브러리는 2026-02-18 기준 NVD 취약점 미등록 최신 버전
- FastAPI 기반 REST API 서비스 구성
- SQLAlchemy 2.x ORM 사용 (SQLite ↔ PostgreSQL 전환 용이)
- Docker Compose 기반 전체 서비스 통합 기동
- 각 서비스는 독립적으로 개발/배포 가능한 구조

---

## 2. 전체 아키텍처

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Docker Compose Network                        │
│                                                                     │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────┐  │
│  │  Service A   │    │  Service B   │    │      Service C       │  │
│  │ 형상관리 수집 │    │  NVD 취약점  │    │    취약점 도출·저장   │  │
│  │    서비스    │    │  수집 서비스  │    │       서비스         │  │
│  │   :8001      │    │   :8002      │    │       :8003          │  │
│  └──────┬───────┘    └──────┬───────┘    └──────────┬───────────┘  │
│         │                   │                        │              │
│         └───────────────────┴──────────┬─────────────┘              │
│                                        │                            │
│                              ┌─────────▼──────────┐                │
│                              │    Local SQLite DB  │                │
│                              │  (→ PostgreSQL 전환) │               │
│                              └────────────────────┘                │
│                                                                     │
│  ┌──────────────┐    ┌──────────────────────────────────────────┐  │
│  │  Service D   │◄───│              Service C                   │  │
│  │  LLM Agent   │    │         (취약점 도출 시 호출)              │  │
│  │  연동 서비스  │    └──────────────────────────────────────────┘  │
│  │   :8004      │                                                   │
│  └──────────────┘                                                   │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                     Service E                                │  │
│  │              관리자 UI (Backend + Frontend)                   │  │
│  │                    :8080 / :3000                             │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘

외부 연동:
  - GitHub API / GitLab API  →  Service A
  - NVD API (nvd.nist.gov)   →  Service B
  - deps.dev API             →  Service A (전이 의존성 수집)
  - OpenAI / Claude API      →  Service D
```

---

## 3. 서비스별 역할 정의

### Service A: 형상관리 라이브러리 수집 서비스 (`vnd-collector`)

| 항목 | 내용 |
|------|------|
| 역할 | GitHub/GitLab 저장소에서 의존성 파일을 수집하여 라이브러리 정보 및 전이 의존성을 DB에 저장 |
| 트리거 | Webhook 이벤트 또는 주기적 폴링 (push/merge 이벤트) |
| 포트 | 8001 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, GitPython |

**주요 기능:**

- GitHub/GitLab API를 통한 저장소 Clone/Pull
- 언어별 의존성 파일 파싱 (직접 의존성)
- **전이 의존성 재귀 수집** — deps.dev API (최대 5단계)
- ecosystem 값 정확하게 구분 저장 (`maven` / `gradle` 분리)
- 라이브러리 계층 구조 저장 (`library_dependencies` 테이블 — Adjacency List)
- 상위(직접) 라이브러리 구분 저장
- 라이브러리 해시키(Hash Key) 생성 및 저장
- 형상 변경 시점 감지 및 증분 저장

**지원 의존성 파일:**

| 언어 | 파일 | ecosystem 값 | 전이 의존성 |
|------|------|------------|-----------|
| Python | requirements.txt, pyproject.toml, Pipfile, setup.py | `pypi` | ✅ deps.dev |
| Node.js | package.json, package-lock.json, yarn.lock | `npm` | ✅ deps.dev |
| Java (Maven) | pom.xml | `maven` | ✅ deps.dev |
| Java (Gradle) | build.gradle, build.gradle.kts | `gradle` | ✅ deps.dev (MAVEN 시스템) |
| Go | go.mod, go.sum | `go` | ✅ deps.dev |
| Ruby | Gemfile, Gemfile.lock | `gem` | ✅ deps.dev (RUBYGEMS 시스템) |
| .NET | *.csproj, Directory.Packages.props | `nuget` | ✅ deps.dev |

---

### Service B: NVD 취약점 수집 서비스 (`vnd-nvd-sync`)

| 항목 | 내용 |
|------|------|
| 역할 | NVD API에서 CVE 취약점 정보를 수집하여 DB에 저장 |
| 트리거 | 초기 전체 수집(페이징 배치) + 매일 야간 증분 업데이트 |
| 포트 | 8002 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |

**주요 기능:**

- NVD REST API v2.0 연동
- **전체 동기화** — 연도별 배치 페이징 (최신 연도 → 1999년 역순)
  - 각 연도 배치 완료 시마다 DB 커밋
  - `last_sync_year` 컬럼으로 중단 후 재시작 지점 기록
- **증분 동기화** — 30일 청크 분할 수집
  - `lastModified` 기준 변경분 수집
  - NVD API 최대 허용 범위(120일) 고려하여 30일 단위 자동 분할
  - 이전 성공 이력 없으면 최근 7일 수집
- CVE ID, CVSS Score, CPE 정보, 영향 받는 버전 범위 저장
- NVD API Key 관리 연동 (Service E)

**NVD API Rate Limit:**

| 조건 | 대기 간격 | 분당 요청 |
|------|---------|---------|
| API Key 없음 | 6초 | ~10회 |
| API Key 있음 | 0.6초 | ~50회 |

---

### Service C: 취약점 도출 서비스 (`vnd-analyzer`)

| 항목 | 내용 |
|------|------|
| 역할 | Service A의 라이브러리 정보와 Service B의 CVE 정보를 매핑하여 취약점 도출 |
| 트리거 | Service A/B 데이터 변경 이벤트 또는 수동 실행 |
| 포트 | 8003 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |

**주요 기능:**

- CPE(Common Platform Enumeration) 기반 라이브러리-CVE 매핑
- 버전 범위 비교 알고리즘 (semver 기반)
- PURL(Package URL) 기반 보완 매핑
- 취약점 도출 결과 저장
- Service D(LLM Agent)를 통한 취약점 조치법 자동 생성
- 분석 이력 버전 관리

---

### Service D: LLM Agent 연동 서비스 (`vnd-llm-agent`)

| 항목 | 내용 |
|------|------|
| 역할 | LLM API를 활용하여 취약점 조치법 생성 |
| 트리거 | Service C의 API 호출 |
| 포트 | 8004 |
| 기술 스택 | Python 3.12, FastAPI, openai, anthropic |

**주요 기능:**

- 다중 LLM 지원 (OpenAI GPT-4o / GPT-4o-mini, Anthropic Claude 3.5 Sonnet / Claude 3 Haiku)
- 취약점 정보 기반 조치법 프롬프트 생성
- CVE ID 기준 응답 캐싱 (TTL 기본 7일, 중복 LLM 호출 방지)
- API Key 관리 연동 (Service E)
- 조치법 응답 구조화 (마크다운 형식)

**조치법 생성 프롬프트 구조:**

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

### Service E: 관리자 UI 서비스 (`vnd-admin`)

| 항목 | 내용 |
|------|------|
| 역할 | 전체 시스템 관리 및 모니터링 UI 제공 |
| 포트 | Backend: 8080, Frontend: 3000 |
| 기술 스택 | Python 3.12, FastAPI (Backend), React 18 + TypeScript (Frontend) |

**주요 기능:**

- 프로젝트(형상관리) 등록/수정/삭제/조회
- API Key 통합 관리 (NVD, LLM, GitHub/GitLab)
- 취약점 현황 대시보드
- 취약점 상세 조회 및 조치 관리 (프로젝트 기반)
- **NVD CVE 데이터 독립 조회**: Service B 수집 CVE를 프로젝트와 무관하게 검색/조회
- **CVE 단위 조치법 관리**: CVE별 관리자 조치법 등록/수정/삭제 및 LLM 조치법 통합 조회
- **NVD 동기화 현황 모니터링**: 수집 이력 조회 및 수동 동기화 트리거
- **의존성 분석 버튼 분리**: 📦 의존성 수집(Service A) / 🔒 취약점 분석(Service C) 독립 실행
- **라이브러리 결과 팝업**: Flat 목록 + Hierarchy(트리) 뷰, 엑셀 다운로드

**주요 페이지 구성:**

| 페이지 | 경로 | 설명 |
|--------|------|------|
| 로그인 | `/login` | JWT 인증 |
| 대시보드 | `/` | 취약점 현황 요약 |
| 프로젝트 목록 | `/projects` | 목록/검색/분석 실행 |
| 프로젝트 상세 | `/projects/:id` | 상세 + 라이브러리 + 취약점 요약 |
| 프로젝트 등록/수정 | `/projects/new`, `/projects/:id/edit` | CRUD |
| API Key 관리 | `/api-keys` | Key 목록/등록/수정/삭제 |
| 취약점 목록 | `/vulnerabilities` | 전체 취약점 목록 |
| 취약점 상세 | `/vulnerabilities/:id` | 상세 + LLM조치법 + 관리자조치법 |
| NVD CVE 목록 | `/cve` | NVD 수집 CVE 전체 목록 조회/검색 |
| NVD CVE 상세 | `/cve/:cve_id` | CVE 상세 + LLM 조치법 + 관리자 조치법 |
| NVD 동기화 현황 | `/nvd-sync` | 수집 이력 조회 및 수동 동기화 트리거 |
| 사용자 관리 | `/users` | 사용자/권한 관리 |
| 감사 로그 | `/audit-logs` | 시스템 감사 로그 |

---

## 4. 요구사항 정의

### 4.1 Service A 요구사항

#### REQ-A-001: 형상관리 저장소 연동
- GitHub / GitLab Personal Access Token 및 OAuth 인증 지원
- Public / Private 저장소 모두 지원
- 브랜치 지정 가능 (기본: main/master)

#### REQ-A-002: 의존성 파일 파싱 및 전이 의존성 수집 (개정)

| 언어 | 파일 | ecosystem 값 | 전이 수집 |
|------|------|------------|---------|
| Python | requirements.txt, pyproject.toml, Pipfile, setup.py | `pypi` | ✅ deps.dev |
| Node.js | package.json, package-lock.json, yarn.lock | `npm` | ✅ deps.dev |
| Java (Maven) | pom.xml | `maven` | ✅ deps.dev |
| Java (Gradle) | build.gradle, build.gradle.kts | `gradle` | ✅ deps.dev (MAVEN 시스템) |
| Go | go.mod, go.sum | `go` | ✅ deps.dev |
| Ruby | Gemfile, Gemfile.lock | `gem` | ✅ deps.dev (RUBYGEMS 시스템) |
| .NET | *.csproj, Directory.Packages.props | `nuget` | ✅ deps.dev |

#### REQ-A-003: 라이브러리 정보 저장 (개정)
- 직접 선언 의존성: 파싱 파일에서 추출 (ecosystem 정확한 값 저장)
- 전이 의존성: deps.dev API로 재귀 수집 (최대 5단계)
- 계층 구조: `library_dependencies` 테이블 (Adjacency List)
- flat / hierarchy 두 가지 API 응답 형식 제공
- 취약점 역추적: CVE 발견 라이브러리 → 직접 의존성 경로 추적

#### REQ-A-004: 변경 감지 및 증분 저장
- Webhook 수신 (GitHub/GitLab push 이벤트), HMAC-SHA256 서명 검증
- 폴링 방식 백업 (Webhook 미설정 시, 기본 1시간 주기)
- 스냅샷 이력 관리 (commit hash 기준)

#### REQ-A-005: 재분석 수동 트리거
- Service E 관리자 화면에서 재분석 버튼 제공

---

### 4.2 Service B 요구사항

#### REQ-B-001: NVD 초기 전체 수집
- NVD REST API v2.0, 페이지네이션 처리 (resultsPerPage 최대 2000)
- 연도별 배치 수집, 중단 후 재시작 가능
- 예상 데이터: 약 25만+ CVE 항목

#### REQ-B-002: 야간 증분 업데이트
- 기본 실행: 매일 02:00 KST, 실패 시 최대 3회 재시도
- 동기화 이력 저장

#### REQ-B-003: CVE 데이터 저장
- CVE ID, 설명, CVSS v3.1/v4.0 Score 및 Vector
- 심각도 (Critical/High/Medium/Low/None)
- CPE 매핑 정보 (영향 받는 제품 및 버전 범위)
- 참조 URL, 공개일, 수정일, CWE 정보

#### REQ-B-004: NVD API Key 관리
- Service E를 통해 API Key 관리
- Key 없이도 동작 (Rate Limit 차이)

---

### 4.3 Service C 요구사항

#### REQ-C-001: 라이브러리-CVE 매핑 분석
- CPE 기반 매핑 (library name + version → CPE URI)
- 버전 범위 비교 (semver, 범위 표현식 지원)
- PURL 기반 매핑 보완

#### REQ-C-002: 취약점 도출 트리거
- Service A 신규 라이브러리 정보 저장 완료 시
- Service B NVD 업데이트 완료 시
- 관리자 수동 실행 시 (Service E)

#### REQ-C-003: LLM 조치법 생성
- CVE 정보 + 라이브러리 정보를 Service D로 전달
- 동일 CVE 조치법 캐싱

#### REQ-C-004: 취약점 결과 저장
- 프로젝트-라이브러리-CVE 연관 정보, 분석 시점, 분석 버전
- LLM 생성 조치법, 취약점 상태 (초기값: 검출됨)

---

### 4.4 Service D 요구사항

#### REQ-D-001: 다중 LLM 지원
- OpenAI (GPT-4o, GPT-4o-mini), Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku)
- 추후 확장 가능한 플러그인 구조

#### REQ-D-002: 취약점 조치법 생성 API
- 입력: CVE ID, 설명, CVSS Score, 영향 받는 라이브러리 정보
- 출력: 구조화된 조치법 (마크다운 형식)

#### REQ-D-003: 응답 캐싱
- CVE ID 기준 캐싱, TTL 기본 7일

#### REQ-D-004: API Key 관리 연동
- Service E를 통해 활성 LLM 제공자 및 Key 동적 로드

---

### 4.5 Service E 요구사항

#### REQ-E-001: 프로젝트 관리

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-001-1 | 형상관리 Config 관리 | GitHub/GitLab 연결 정보 설정 |
| REQ-E-001-2 | 권한 관리 | 사용자별 프로젝트 접근 권한 설정 |
| REQ-E-001-3 | 분석 실행 관리 | Service C 수동 실행/중지/이력 조회 |
| REQ-E-001-4 | 프로젝트 목록 조회 | 등록된 프로젝트 목록 (검색/필터/페이징) |
| REQ-E-001-5 | 프로젝트 상세 조회 | 프로젝트 정보 + 라이브러리 목록 + 취약점 요약 |
| REQ-E-001-6 | 프로젝트 등록/수정/삭제 | CRUD 기능 |
| REQ-E-001-7 | 편의 기능 | 수동 Pull/분석 트리거, 분석 이력 조회 |

#### REQ-E-002: API Key 관리

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-002-1 | NVD API Key 관리 | NVD API Key 등록/수정/삭제 |
| REQ-E-002-2 | LLM API Config 관리 | LLM 제공자 선택, 모델 설정, API Key 관리 |
| REQ-E-002-3 | GitHub/GitLab Token 관리 | 형상관리 인증 토큰 관리 |
| REQ-E-002-4 | Key 목록/상세 화면 | 등록된 Key 목록 조회 (Key 값 마스킹 처리) |

#### REQ-E-003: 취약점 관리 (프로젝트 기반)

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-003-1 | 프로젝트별 취약점 조회 | 프로젝트 선택 후 취약점 목록 조회 |
| REQ-E-003-2 | 취약점 목록/상세 조회 | CVE ID, 심각도, 상태, 담당자 등 표시 |
| REQ-E-003-3 | LLM 분석 정보 확인 | 취약점 상세에서 LLM 생성 조치법 표시 |
| REQ-E-003-4 | 조치 일정 관리 | 상태(검출/조치예정/조치중/조치완료) 및 예정일 관리 |
| REQ-E-003-5 | 담당자 지정 관리 | 취약점별 담당자 지정/변경 |
| REQ-E-003-6 | 관리자 조치법 등록 | LLM 조치법 외 관리자 직접 조치법 등록/수정 |
| REQ-E-003-7 | 통합 조치법 조회 | 상세 조회 시 LLM 조치법 + 관리자 조치법 통합 표시 |

#### REQ-E-004: NVD CVE 데이터 관리 (독립 조회)

> Service B에서 수집한 NVD CVE 원본 데이터를 프로젝트와 무관하게 독립적으로 조회하고, CVE 단위로 조치법을 등록·관리하는 기능.

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-004-1 | CVE 목록 조회 | NVD에서 수집한 전체 CVE 목록 조회 (검색/필터/페이징) |
| REQ-E-004-2 | CVE 검색 및 필터 | CVE ID, 키워드, 심각도, CVSS Score 범위, 공개일 기간 필터 |
| REQ-E-004-3 | CVE 상세 조회 | CVE 기본 정보(설명, CVSS, CWE, CPE, 참조 URL) 표시 |
| REQ-E-004-4 | CVE 조치법 등록 | CVE 단위로 관리자 조치법 등록/수정/삭제 |
| REQ-E-004-5 | CVE 조치법 조회 | LLM 생성 조치법 + 관리자 등록 조치법 통합 표시 |
| REQ-E-004-6 | NVD 동기화 현황 | 마지막 동기화 시간, 수집 건수, 성공/실패 상태 조회 |
| REQ-E-004-7 | 수동 동기화 트리거 | NVD 전체/증분 동기화 수동 실행 |
| REQ-E-004-8 | CVE-프로젝트 연관 조회 | CVE가 영향을 미치는 등록된 프로젝트 목록 역방향 조회 |

---

### 4.6 비기능 요구사항

| 항목 | 목표 |
|------|------|
| NVD 초기 전체 수집 | 24시간 이내 완료 |
| 취약점 도출 분석 | 프로젝트당 5분 이내 |
| 관리자 UI 페이지 로딩 | 3초 이내 |
| API Key 저장 | AES-256 또는 Fernet 암호화 |
| JWT 인증 | 관리자 UI 접근 시 필수 |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 (SQLAlchemy ORM) |
| LLM 확장 | 새로운 제공자 추가 용이한 플러그인 구조 |
| 기동 방식 | Docker Compose 단일 명령 기동 |
| 로그 | JSON 형식 구조화 로그, 헬스체크 엔드포인트 제공 |

---

## 5. 데이터베이스 설계

### 5.1 DB 전략

| 환경 | DB | 비고 |
|------|-----|------|
| 개발/로컬 | SQLite | 파일 기반, 설치 불필요 |
| 운영 | PostgreSQL | Docker 컨테이너 또는 외부 RDS |

ORM: SQLAlchemy 2.x (DB 추상화로 전환 용이)

### 5.2 테이블 구조

```
[프로젝트 관련]
projects                  - 등록된 형상관리 프로젝트 목록
project_repositories      - 프로젝트별 저장소 정보 (GitHub/GitLab URL 등)
project_snapshots         - 형상 변경 시점별 스냅샷 이력

[라이브러리 관련]
libraries                 - 수집된 라이브러리 마스터 정보
project_libraries         - 프로젝트-라이브러리 매핑 (스냅샷별, is_direct 포함)
library_dependencies      - 라이브러리 계층 관계 (Adjacency List) ← 신규
library_hash_keys         - 라이브러리 해시키 정보

[NVD 취약점 관련]
cve_entries               - CVE 기본 정보 (ID, 설명, CVSS Score)
cve_cpe_matches           - CVE-CPE 매핑 (영향 받는 제품/버전)
cve_admin_notes           - CVE 단위 관리자 조치법 (프로젝트 무관 독립 관리)
nvd_sync_history          - NVD 동기화 이력

[취약점 도출 관련]
vulnerability_results     - 도출된 취약점 결과
vulnerability_llm_advice  - LLM이 생성한 조치법
vulnerability_admin_notes - 관리자가 등록한 조치법 (프로젝트 취약점 기반)
vulnerability_actions     - 취약점 조치 일정/상태 관리

[공통 관련]
api_keys                  - API Key 통합 관리 (암호화 저장)
users                     - 관리자 사용자 정보
user_roles                - 사용자 권한 관리
audit_logs                - 시스템 감사 로그
```

### 5.3 주요 모델 정의

#### CVEEntry

```python
CVEEntry:
    cve_id: str              # CVE-2024-XXXXX
    description: str         # 취약점 설명
    cvss_v3_score: float     # CVSS v3 Score
    cvss_v3_vector: str      # CVSS v3 Vector String
    cvss_v4_score: float     # CVSS v4 Score (있는 경우)
    severity: str            # CRITICAL/HIGH/MEDIUM/LOW/NONE
    published_date: datetime
    last_modified_date: datetime
    cwe_ids: list[str]       # CWE-XXX
    reference_urls: list[str]
```

#### CVECPEMatch

```python
CVECPEMatch:
    cve_id: str
    cpe_uri: str                      # cpe:2.3:a:vendor:product:version:...
    version_start_including: str
    version_start_excluding: str
    version_end_including: str
    version_end_excluding: str
```

#### CVEAdminNote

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

#### LibraryDependency (신규)

```sql
CREATE TABLE library_dependencies (
    id              INTEGER PRIMARY KEY,
    snapshot_id     INTEGER NOT NULL REFERENCES project_snapshots(id) ON DELETE CASCADE,
    parent_lib_id   INTEGER REFERENCES libraries(id),  -- NULL = 루트(직접 의존성)
    child_lib_id    INTEGER NOT NULL REFERENCES libraries(id),
    depth           INTEGER NOT NULL DEFAULT 0,        -- 0=직접, 1=1단계 전이, ...
    dependency_type VARCHAR(50),                       -- "compile", "runtime", "test", "optional"
    scope           VARCHAR(50),                       -- "direct", "transitive"
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(snapshot_id, parent_lib_id, child_lib_id)
);
```

---

## 6. 서비스 간 통신 설계

### 6.1 통신 방식

- **동기 통신**: REST API (FastAPI → httpx 클라이언트)
- **비동기 이벤트**: 내부 이벤트 큐 (초기: 단순 HTTP 콜백, 추후 Redis/Kafka 확장 고려)

### 6.2 API 통신 흐름

```
[형상 변경 감지 흐름]
GitHub/GitLab Webhook → Service A → deps.dev API (전이 의존성)
                     → DB 저장 → Service C 트리거 알림

[NVD 업데이트 흐름]
스케줄러(매일 02:00) → Service B → NVD API → DB 저장 → Service C 트리거 알림

[취약점 도출 흐름]
Service C → Service A DB 조회 → Service B DB 조회
         → CPE 매핑 분석 → 취약점 도출
         → Service D 호출 (LLM 조치법 생성)
         → 결과 DB 저장

[관리자 UI 흐름]
Service E Frontend → Service E Backend API → 각 서비스 DB 조회/조작

[NVD CVE 독립 조회 흐름]
Service E Frontend → Service E Backend API → cve_entries/cve_cpe_matches DB 직접 조회
                  → CVE 단위 조치법 등록 → cve_admin_notes DB 저장
                  → LLM 조치법 요청 시 → Service D 호출 → 결과 통합 반환
```

---

## 7. 보안 설계

| 항목 | 내용 |
|------|------|
| API 인증 | JWT 토큰 기반 인증 (Service E 관리자 로그인) |
| API Key 저장 | AES-256 또는 Fernet 암호화 저장 |
| 서비스 간 통신 | 내부 Docker 네트워크 (외부 노출 최소화) |
| Webhook 검증 | GitHub/GitLab Webhook Secret HMAC-SHA256 서명 검증 |
| 감사 로그 | 주요 작업(등록/수정/삭제/분석 실행) 로그 저장 |
| HTTPS | 운영 환경 지원 |

---

## 8. 개발 Task 상세

### 8.1 전체 디렉토리 구조

```
vnd-check/
├── docs/
│   ├── architecture.md
│   ├── requirements.md
│   ├── dev-tasks.md
│   ├── transitive-dependency-design.md
│   └── dev-plan-integrated.md          # 본 문서
├── common/
│   ├── models/
│   │   └── library.py                  # LibraryDependency 포함
│   ├── schemas/
│   └── utils/
│       └── hash.py                     # generate_purl() gradle 매핑 포함
├── service-a-collector/
├── service-b-nvd-sync/
├── service-c-analyzer/
├── service-d-llm-agent/
├── service-e-admin/
│   ├── backend/
│   └── frontend/
├── docker-compose.yml
├── docker-compose.dev.yml
├── .env.example
└── README.md
```

---

### Phase 0: 프로젝트 기반 구조 설정

#### TASK-0-001: 전체 디렉토리 구조 생성
산출물: 디렉토리 구조, .gitignore, README.md 초안

#### TASK-0-002: 공통 DB 모델 및 마이그레이션 설정

작업 내용:
- SQLAlchemy Base 모델 정의
- Alembic 마이그레이션 설정
- 공통 테이블 DDL 작성 (위 5.2 테이블 구조 전체 포함)
- `library_dependencies` 테이블 포함 (신규, Adjacency List)

산출물: `common/models/*.py`, `alembic/` 설정

#### TASK-0-003: Docker Compose 기본 설정

작업 내용:
- `docker-compose.yml` 작성 (전체 서비스)
- 각 서비스 Dockerfile 템플릿 작성
- 공유 볼륨 설정 (SQLite DB 파일), 내부 네트워크 설정
- `.env.example` 작성

산출물: `docker-compose.yml`, 각 서비스 `Dockerfile`

---

### Phase 1: Service A — 형상관리 라이브러리 수집 서비스

#### TASK-A-001: FastAPI 프로젝트 초기화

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
│   │   ├── github_service.py       # GitHub API 연동 (401/403 fallback 포함)
│   │   ├── gitlab_service.py
│   │   ├── parser_service.py
│   │   ├── collector_service.py    # 전이 의존성 수집 orchestration 포함
│   │   └── deps_dev_client.py      # 신규: deps.dev API 클라이언트
│   ├── parsers/
│   │   ├── base_parser.py
│   │   ├── python_parser.py
│   │   ├── nodejs_parser.py
│   │   ├── java_parser.py          # gradle ecosystem 분리, 변수 치환 수정 완료
│   │   ├── go_ruby_parser.py
│   │   └── dotnet_parser.py
│   ├── models/
│   └── schemas/
├── requirements.txt
└── Dockerfile
```

#### TASK-A-002: GitHub/GitLab API 연동 모듈

- GitHub REST API v3, GitLab REST API v4 연동
- 저장소 정보 조회, 파일 내용 조회, 커밋 이력 조회, Webhook 등록/삭제
- 인증: Personal Access Token, OAuth Token
- **공개 저장소 fallback**: 401/403 시 토큰 없이 재시도

#### TASK-A-003: 언어별 의존성 파서 구현

파서 출력 형식:

```python
{
    "name": "requests",
    "version": "2.31.0",
    "ecosystem": "pypi",       # gradle/maven 정확하게 구분
    "is_direct": True,
    "hash_key": "sha256:...",
    "cpe": "cpe:2.3:a:python-requests:requests:2.31.0:*:*:*:*:*:*:*"
}
```

**java_parser.py 핵심 수정사항:**
- `ext {}` 변수 추출 + `${var}` 치환 (`_extract_gradle_variables()`, `_resolve_gradle_version()`)
- Gradle 파일 → `ecosystem="gradle"` 저장 (pom.xml은 `ecosystem="maven"` 유지)
- 정규식 수정 (따옴표/괄호 trim 오류 수정)
- BOM 관리 버전 처리 (버전 없는 의존성 → `unknown` 대신 BOM 해소)

#### TASK-A-004: 변경 감지 및 저장 로직

- Webhook 수신 엔드포인트 (`POST /webhooks/github`, `POST /webhooks/gitlab`)
- Webhook HMAC-SHA256 서명 검증
- 변경된 파일 목록에서 의존성 파일 필터링
- 스냅샷 생성 및 저장 (commit hash 기준)
- 폴링 스케줄러 (APScheduler, 1시간 주기)

#### TASK-A-005: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | /api/v1/projects | 프로젝트 목록 |
| POST | /api/v1/projects | 프로젝트 등록 |
| GET | /api/v1/projects/{id} | 프로젝트 상세 |
| PUT | /api/v1/projects/{id} | 프로젝트 수정 |
| DELETE | /api/v1/projects/{id} | 프로젝트 삭제 |
| POST | /api/v1/projects/{id}/analyze | 수동 분석 트리거 (의존성 수집) |
| GET | /api/v1/projects/{id}/libraries | 라이브러리 목록 (flat) |
| GET | /api/v1/projects/{id}/libraries/tree | 라이브러리 계층 트리 (신규) |
| GET | /api/v1/projects/{id}/snapshots | 스냅샷 이력 |
| GET | /api/v1/libraries/{lib_id}/dependents | 역추적: 해당 라이브러리 사용 부모 조회 (신규) |
| POST | /webhooks/github | GitHub Webhook 수신 |
| POST | /webhooks/gitlab | GitLab Webhook 수신 |
| GET | /health | 헬스체크 |

---

### Phase 2: Service B — NVD 취약점 수집 서비스

#### TASK-B-001: FastAPI 프로젝트 초기화

```
service-b-nvd-sync/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── nvd.py
│   │   └── cve.py
│   ├── services/
│   │   ├── nvd_api_service.py
│   │   ├── sync_service.py
│   │   └── scheduler_service.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### TASK-B-002: NVD API 연동 모듈

- NVD REST API v2.0 클라이언트
- Base URL: `https://services.nvd.nist.gov/rest/json/cves/2.0`
- 페이지네이션 처리, Rate Limit 처리, 지수 백오프 재시도

#### TASK-B-003: CVE 데이터 파싱 및 저장

CVEEntry / CVECPEMatch 모델 기준 저장 (5.3 참고)

#### TASK-B-004: 스케줄러 설정

- APScheduler 기반 야간 스케줄러, 기본 실행 02:00 KST
- 동기화 이력 저장, 수동 동기화 트리거 API

#### TASK-B-005: REST API 엔드포인트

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

### Phase 3: Service C — 취약점 도출 서비스

#### TASK-C-001: FastAPI 프로젝트 초기화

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
│   │   ├── cpe_matcher.py
│   │   ├── version_comparator.py
│   │   ├── llm_client.py
│   │   └── collector_client.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### TASK-C-002: CPE 매핑 엔진 구현

- 라이브러리명 → CPE URI 변환 로직
- 패키지 생태계별 CPE 패턴 매핑 테이블
- 버전 범위 비교 (`packaging` 라이브러리 활용)
- PURL 기반 보완 매핑

#### TASK-C-003: 취약점 도출 및 저장 로직

- 프로젝트별 라이브러리 목록 조회 (Service A DB)
- 라이브러리별 CVE 매핑 (Service B DB)
- 취약점 결과 저장 + Service D 호출하여 LLM 조치법 저장

#### TASK-C-004: REST API 엔드포인트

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

### Phase 4: Service D — LLM Agent 연동 서비스

#### TASK-D-001: FastAPI 프로젝트 초기화

```
service-d-llm-agent/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── api/v1/
│   │   └── llm.py
│   ├── services/
│   │   ├── llm_service.py
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── cache_service.py
│   │   └── prompt_builder.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### TASK-D-002: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/advice | 취약점 조치법 생성 |
| GET | /api/v1/advice/{cve_id} | 캐시된 조치법 조회 |
| DELETE | /api/v1/advice/{cve_id}/cache | 캐시 삭제 |
| GET | /api/v1/providers | 사용 가능한 LLM 제공자 목록 |
| GET | /health | 헬스체크 |

---

### Phase 5: Service E — 관리자 UI 서비스

#### TASK-E-001: 백엔드 FastAPI 초기화

```
service-e-admin/backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── auth/
│   │   ├── jwt.py
│   │   └── dependencies.py
│   ├── api/v1/
│   │   ├── auth.py
│   │   ├── projects.py             # analyze/vuln-analyze/snapshots/libraries/tree 프록시 포함
│   │   ├── api_keys.py
│   │   ├── vulnerabilities.py
│   │   ├── cve.py
│   │   ├── users.py
│   │   └── dashboard.py
│   └── services/
│       ├── project_service.py
│       ├── api_key_service.py
│       ├── vulnerability_service.py
│       └── cve_service.py
├── requirements.txt
└── Dockerfile
```

#### TASK-E-002: 프론트엔드 React 초기화

기술 스택: React 18 + TypeScript, Vite 6, React Router v6, Axios, Recharts, React Query, SheetJS(`xlsx`)

#### TASK-E-003: 취약점 관리 핵심 화면 구현 (프로젝트 기반)

**취약점 목록 화면**: 프로젝트별/심각도별/상태별/담당자별 필터, 페이지네이션

**취약점 상세 화면**:
- CVE 기본 정보 (ID, 설명, CVSS Score, 심각도)
- 영향 받는 라이브러리 정보
- LLM 생성 조치법 (마크다운 렌더링)
- 관리자 조치법 (등록/수정/삭제)
- 조치 상태 변경, 예정일 설정, 담당자 지정
- 조치 이력 타임라인

#### TASK-E-004: 라이브러리 결과 팝업 (분석 버튼 분리 + 계층 뷰)

**프로젝트 목록 버튼 구성**:
- **📦 의존성** 버튼: Service A 호출 (의존성 수집)
- **🔒 취약점** 버튼: Service C 호출 (CVE 매핑 분석)
- **📋 결과** 버튼: 분석 완료 후 활성화, 결과 팝업 오픈
- **분석 상태 배지**: 3초 주기 폴링 (`✅완료` / `⏳분석중` / `❌실패` / `🕐대기중`)

**라이브러리 결과 팝업 (`LibraryResultModal.tsx`)**:

| 탭 | 내용 |
|----|------|
| **📋 목록 (Flat)** | 전체 라이브러리 테이블 + 엑셀 다운로드 |
| **🌳 계층 (Hierarchy)** | 직접 의존성 루트 기준 트리 (접기/펼치기) |

Flat 탭 기능: 생태계별 통계 배지 클릭 필터, 라이브러리명/버전 실시간 검색, Direct/Transitive 구분 체크박스, SheetJS 엑셀 다운로드

Hierarchy 탭 기능: ecosystem 배지 컬러코딩, 자식 수 표시, 접기/펼치기 인터랙션

엑셀 시트 구성:
- 시트 1: 라이브러리 목록 (No/이름/버전/생태계/유형/소스파일/PURL/CPE)
- 시트 2: 분석 정보 (프로젝트명/커밋/분석일시 등)
- 파일명: `{project_name}_libraries_{날짜}.xlsx`

#### TASK-E-005: NVD CVE 데이터 독립 조회 및 조치법 관리 화면

**백엔드 API (`cve.py`)**:

| Method | Path | 설명 |
|--------|------|------|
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

**CVE 목록 화면 (`/cve`)**: CVE ID 직접 검색, 키워드 검색, 심각도/CVSS Score 범위/공개일 필터, 정렬(최신 수집일/CVSS Score/공개일), 페이지네이션

**CVE 상세 화면 (`/cve/:cve_id`)**: CVE 기본 정보, CPE 정보, 참조 URL, LLM 생성 조치법 탭, 관리자 조치법 탭, 영향 프로젝트 탭

**NVD 동기화 현황 화면 (`/nvd-sync`)**: 마지막 동기화 시간/건수/상태, 동기화 이력 테이블, 전체/증분 수동 실행 버튼

---

### Phase 6: 통합 및 Docker 설정

#### TASK-F-001: Docker Compose 통합

```yaml
version: '3.9'
services:
  vnd-collector:    # Service A - 8001
  vnd-nvd-sync:     # Service B - 8002
  vnd-analyzer:     # Service C - 8003
  vnd-llm-agent:    # Service D - 8004
  vnd-admin-api:    # Service E Backend - 8080
  vnd-admin-ui:     # Service E Frontend - 3000

volumes:
  vnd-db-data:      # SQLite DB 파일 공유 볼륨

networks:
  vnd-internal:     # 서비스 간 내부 통신
```

#### TASK-F-002: 환경변수 설정 (`.env.example`)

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

## 9. 전이 의존성 수집 설계

### 9.1 deps.dev API 활용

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

인증 불필요 (공개 API) / Rate limit: 100 req/s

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

### 9.3 PURL 생성 ecosystem 매핑

```python
ECOSYSTEM_PURL_MAP = {
    "pypi":   "pypi",
    "npm":    "npm",
    "maven":  "maven",
    "gradle": "maven",  # PURL spec 기준 Gradle 패키지 타입은 pkg:maven
    "go":     "golang",
    "gem":    "gem",
    "nuget":  "nuget",
}
```

### 9.4 전이 의존성 수집 흐름

```
1. 파일 파싱 (직접 의존성, ecosystem 정확한 값 저장)
   └─ gradle/maven 구분, ext{} 변수 치환, BOM 해소

2. deps.dev API 재귀 수집
   └─ 직접 의존성 목록 → 병렬 API 호출 (asyncio.gather)
   └─ 각 응답에서 children 재귀 탐색
   └─ max_depth=5 / in-memory seen_set으로 중복/순환 차단

3. DB 저장
   └─ libraries: 고유 라이브러리 (name+version+ecosystem)
   └─ project_libraries: 직접 의존성 (is_direct=True)
   └─ library_dependencies: 전체 계층 관계 (parent→child, Adjacency List)
```

### 9.5 tree API 응답 형식 (`/projects/{id}/libraries/tree`)

```json
{
  "project_id": 2,
  "snapshot": { "id": 16, "status": "done" },
  "tree": [
    {
      "id": 10,
      "name": "org.springframework.boot:spring-boot-starter-web",
      "version": "3.2.0",
      "ecosystem": "gradle",
      "depth": 0,
      "is_direct": true,
      "children": [
        {
          "name": "org.springframework:spring-webmvc",
          "version": "6.1.15",
          "ecosystem": "maven",
          "depth": 1,
          "children": [...]
        }
      ]
    }
  ],
  "flat": [...]
}
```

---

## 10. 배포 구조

```
Docker Compose 서비스 구성:

vnd-collector    (Service A) ── 포트 8001
vnd-nvd-sync     (Service B) ── 포트 8002
vnd-analyzer     (Service C) ── 포트 8003
vnd-llm-agent    (Service D) ── 포트 8004
vnd-admin-api    (Service E Backend) ── 포트 8080
vnd-admin-ui     (Service E Frontend) ── 포트 3000

공유 볼륨: vnd-db-data (SQLite DB 파일)
내부 네트워크: vnd-internal
```

---

## 11. 기술 스택 및 라이브러리 버전

### 11.1 공통 기술 스택

| 구분 | 기술 | 버전 |
|------|------|------|
| 언어 | Python | 3.12.x |
| Web Framework | FastAPI | 0.115.x |
| ORM | SQLAlchemy | 2.0.x |
| DB Migration | Alembic | 1.14.x |
| HTTP Client | httpx | 0.28.x |
| 스케줄러 | APScheduler | 3.10.x |
| 인증 | python-jose, passlib | 최신 안전 버전 |
| LLM | openai, anthropic | 최신 안전 버전 |
| Git 연동 | GitPython | 3.1.x |
| 컨테이너 | Docker, Docker Compose | 최신 안정 버전 |
| Frontend | React | 18.x |
| Frontend Build | Vite | 6.x |

### 11.2 라이브러리 버전 목록 (2026-02-18 기준)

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
| xlsx (SheetJS) | 최신 | Frontend 엑셀 생성 |

---

## 12. 개발 우선순위 및 일정

| 단계 | 내용 | 예상 기간 | 상태 |
|------|------|-----------|------|
| Phase 0 | 기반 구조 설정 | 1일 | - |
| Phase 1 | Service A 구현 (전이 의존성 포함) | 4일 | - |
| Phase 2 | Service B 구현 | 2일 | - |
| Phase 3 | Service C 구현 | 3일 | - |
| Phase 4 | Service D 구현 | 2일 | - |
| Phase 5 | Service E 구현 | 6일 | - |
| Phase 6 | 통합 및 테스트 | 2일 | - |
| **합계** | | **약 20일** | |

> Phase 1은 전이 의존성(deps.dev API) 연동 구현이 추가되어 기존 3일 → 4일로 조정.  
> Phase 5는 라이브러리 결과 팝업 Hierarchy View 및 분석 버튼 분리 구현이 추가되어 5일 → 6일로 조정.

---

## 13. 구현 이력

### IMPL-2026-02-19-001: 분석 버튼 분리 및 상태 표시

**배경**: 프로젝트 관리 화면에서 의존성 수집과 취약점 분석이 단일 버튼으로 묶여 있어 혼동 발생

**구현 내용**:
- **📦 의존성** 버튼: Service A (`POST /api/v1/projects/{id}/analyze`) 호출
- **🔒 취약점** 버튼: Service C (`POST /api/v1/analyze`) 호출
- **분석 상태 배지**: 최신 스냅샷 상태를 3초 주기 폴링으로 실시간 표시 (`✅완료` / `⏳분석중` / `❌실패` / `🕐대기중`)

**수정 파일**:

| 파일 | 변경 내용 |
|------|---------|
| `service-a-collector/app/services/github_service.py` | GitHub API 401/403 시 토큰 없이 재시도 fallback 추가 |
| `service-e-admin/backend/app/api/v1/projects.py` | `/analyze`, `/vuln-analyze`, `/snapshots` 엔드포인트 추가 |
| `service-e-admin/frontend/src/pages/ProjectsPage.tsx` | 버튼 분리, 상태 배지 표시 |

---

### IMPL-2026-02-19-002: 의존성 분석 결과 팝업 및 엑셀 다운로드

**배경**: 분석 완료 후 수집된 라이브러리 목록을 화면에서 확인하고 엑셀로 내보낼 방법 부재

**신규 API**:

| 서비스 | 엔드포인트 | 설명 |
|--------|-----------|------|
| Service A | `GET /api/v1/projects/{id}/libraries` | 라이브러리 목록 |
| Service E | `GET /api/v1/projects/{id}/libraries` | Service A 프록시 |

**수정 파일**:

| 파일 | 변경 내용 |
|------|---------|
| `service-a-collector/app/api/v1/projects.py` | `GET /{id}/libraries` 엔드포인트 추가 |
| `service-e-admin/backend/app/api/v1/projects.py` | `GET /{id}/libraries` 프록시 추가 |
| `service-e-admin/frontend/src/api/client.ts` | `projectsApi.libraries()` 메서드 추가 |
| `service-e-admin/frontend/src/components/LibraryResultModal.tsx` | 신규 생성 |
| `service-e-admin/frontend/src/pages/ProjectsPage.tsx` | 📋 결과 버튼 및 모달 통합 |

**의존성 추가**: `npm install xlsx`

---

### IMPL-2026-02-19-003: 전이 의존성 계층 분석 (Transitive Dependency Tree)

**배경**: 직접 선언 의존성만 수집되어 전이 의존성(indirect) 미수집, ecosystem 명칭 오류

**수정 내용**:

| 파일 | 변경 유형 | 내용 |
|------|----------|------|
| `service-a-collector/app/parsers/java_parser.py` | 수정 | ecosystem 분리(gradle/maven), 변수 치환, 정규식 수정 |
| `common/utils/hash.py` | 수정 | `generate_purl()`에 `gradle` → `maven` 매핑 추가 |
| `common/models/library.py` | 수정 | `LibraryDependency` 모델 추가 |
| `service-a-collector/app/services/deps_dev_client.py` | 신규 | 전체 생태계 deps.dev API 클라이언트 |
| `service-a-collector/app/services/collector_service.py` | 수정 | 전이 의존성 수집 흐름 추가 |
| `service-a-collector/app/api/v1/projects.py` | 수정 | `/libraries/tree` 엔드포인트 추가 |
| `service-e-admin/backend/app/api/v1/projects.py` | 수정 | tree API 프록시 추가 |
| `service-e-admin/frontend/src/api/client.ts` | 수정 | `libraryTree()` 클라이언트 함수 추가 |
| `service-e-admin/frontend/src/components/LibraryResultModal.tsx` | 수정 | Hierarchy View 탭 추가 |

**구현 완료 기능**:
- ✅ java_parser.py Gradle 파싱 오류 수정 (변수 치환, 정규식, ecosystem 분리)
- ✅ deps.dev API 클라이언트 (전체 7개 생태계 지원, 비동기 병렬 처리, max_depth=5)
- ✅ LibraryDependency 모델 (Adjacency List)
- ✅ `/libraries/tree` 엔드포인트
- ✅ Hierarchy View 탭 (접기/펼치기, ecosystem 배지 컬러코딩)

**미구현 (향후 과제)**:
- ☐ `library_dependencies` 테이블 DB migration 실행 확인
- ☐ 취약점 연동 시 취약 노드 빨간색 하이라이트
- ☐ 역추적 API: `/libraries/{lib_id}/dependents`

---

## 14. 향후 확장 고려사항

### 14.1 기능 확장

| 항목 | 설명 | 우선순위 |
|------|------|---------|
| 취약 노드 하이라이트 | Hierarchy View에서 CVE 발견 라이브러리 빨간색 표시 | 높음 |
| 역추적 API | `/libraries/{lib_id}/dependents` (취약 라이브러리 → 직접 의존성 경로) | 높음 |
| 알림 기능 | 신규 Critical/High 취약점 발견 시 이메일/Slack 알림 | 중간 |
| 조치 예정일 알림 | 조치 예정일 초과 시 담당자 알림 | 중간 |
| 보고서 기능 | 프로젝트별 취약점 현황 보고서 (PDF/Excel) | 중간 |
| False Positive 관리 | 오탐 취약점 제외 처리 및 이력 관리 | 중간 |
| SBOM 출력 | CycloneDX 또는 SPDX 형식 SBOM 파일 생성/다운로드 | 낮음 |

### 14.2 아키텍처 확장

| 항목 | 설명 |
|------|------|
| 멀티 테넌시 | 조직/팀별 프로젝트 격리 |
| 메시지 큐 | 서비스 간 비동기 이벤트에 Redis / Kafka 도입 |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 |
| 스케일 아웃 | 각 서비스 독립 컨테이너 스케일링 |

### 14.3 보안 강화

| 항목 | 설명 |
|------|------|
| HTTPS | 운영 환경 TLS/SSL 적용 |
| API Rate Limiting | NVD / LLM API 호출 제한 관리 |
| 헬스체크 | 각 서비스 `/health` 엔드포인트 모니터링 연동 |
