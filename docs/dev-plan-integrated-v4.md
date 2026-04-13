# MSA 소스코드 취약점 분석 시스템 — 통합 개발 계획서

> 최종 통합 버전: **v4.0**
> 최종 업데이트: 2026-02-23
> 통합 기준 문서: architecture.md v1.0 / requirements.md v1.0 / dev-tasks.md v1.0 / transitive-dependency-design.md (2026-02-19 최종)
> v4.0 변경사항: CVE 수집·매핑 전면 교체 (NVD 제거) / 컨테이너 이미지 취약점 스캔 신규 (Service F) / Admin UI React → AdminLTE 3 + HTML5 / 역할별 권한 체계 상세화 / 긴급 Push 알림 기능 신규 설계

---

## 목차

1. [시스템 개요](#1-시스템-개요)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [서비스별 역할 정의](#3-서비스별-역할-정의)
4. [요구사항 정의](#4-요구사항-정의)
5. [데이터베이스 설계](#5-데이터베이스-설계)
6. [서비스 간 통신 설계](#6-서비스-간-통신-설계)
7. [보안 설계](#7-보안-설계)
8. [역할별 권한 체계](#8-역할별-권한-체계)
9. [긴급 Push 알림 기능 설계](#9-긴급-push-알림-기능-설계)
10. [개발 Task 상세](#10-개발-task-상세)
11. [전이 의존성 수집 설계](#11-전이-의존성-수집-설계)
12. [배포 구조](#12-배포-구조)
13. [기술 스택 및 라이브러리 버전](#13-기술-스택-및-라이브러리-버전)
14. [개발 우선순위 및 일정](#14-개발-우선순위-및-일정)
15. [구현 이력](#15-구현-이력)
16. [향후 확장 고려사항](#16-향후-확장-고려사항)

---

## 1. 시스템 개요

### 1.1 목적

다양한 소프트웨어 프로젝트의 형상관리 저장소(GitHub / GitLab)를 자동으로 분석하여 사용 중인 라이브러리의 보안 취약점을 식별하고, 컨테이너 이미지 취약점까지 통합 관리하며, LLM을 활용한 조치법을 제공하는 MSA 기반 통합 취약점 관리 시스템.

### 1.2 이해관계자 및 역할

| 역할 | 명칭 | 설명 |
|------|------|------|
| **AP 파트** | 개발팀 담당자 | 본인 파트 프로젝트의 취약점 현황 확인 및 조치 수행 |
| **거버닝 파트** | 보안 담당자 | 전체 취약점 현황 모니터링, 조치 승인/반려, 긴급 알림 발송 |
| **관리 파트** | 시스템 관리자 | 전체 시스템 설정 및 관리, 사용자/API Key 관리 |

### 1.3 개발 원칙

- Python 3.12 사용, 모든 라이브러리는 2026-02-18 기준 NVD 취약점 미등록 최신 버전
- FastAPI 기반 REST API 서비스 구성 (Backend)
- **Admin UI: FastAPI + Jinja2 SSR + AdminLTE 3.x (Bootstrap 5 기반)** — React SPA 제거
- SQLAlchemy 2.x ORM 사용 (SQLite ↔ PostgreSQL 전환 용이)
- Docker Compose 기반 전체 서비스 통합 기동
- 각 서비스는 독립적으로 개발/배포 가능한 구조

### 1.4 v4.0 주요 변경사항 요약

| 구분 | v3.0 | v4.0 |
|------|------|------|
| CVE 수집 | NVD REST API v2.0 | CVE List V5 GitHub (git clone + daily delta ZIP) |
| 취약점 매핑 | CPE 기반 매핑 | OSV.dev QueryBatch (PURL 배치 요청) |
| CVSS 데이터 | NVD 내장 | CVE List V5 → OSV severity → None fallback |
| 컨테이너 스캔 | 미지원 | Service F (vnd-image-scanner, Trivy CLI) 신규 추가 |
| Admin UI | React 18 + Vite | FastAPI + Jinja2 + AdminLTE 3.x |
| 역할 권한 | 기본 정의 | AP / 거버닝 / 관리 파트 상세 권한 명세 |
| 긴급 알림 | 미지원 | Push 알림 발송/수신/확인 처리 설계 |

---

## 2. 전체 아키텍처

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Docker Compose Network                          │
│                                                                         │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐  │
│  │  Service A   │    │  Service B   │    │       Service C          │  │
│  │ 형상관리 수집 │    │ CVE 수집     │    │    취약점 도출·저장      │  │
│  │   서비스     │    │ (CVE List V5 │    │       서비스             │  │
│  │   :8001      │    │  + OSV.dev)  │    │       :8003              │  │
│  │              │    │   :8002      │    │                          │  │
│  └──────┬───────┘    └──────┬───────┘    └──────────┬───────────────┘  │
│         │                   │                        │                  │
│         └───────────────────┴──────────┬─────────────┘                  │
│                                        │                                │
│                              ┌─────────▼──────────┐                    │
│                              │    Local SQLite DB  │                    │
│                              │  (→ PostgreSQL 전환) │                   │
│                              └────────────────────┘                    │
│                                                                         │
│  ┌──────────────┐    ┌──────────────────────────────────────────────┐  │
│  │  Service D   │◄───│              Service C                       │  │
│  │  LLM Agent   │    │         (취약점 도출 시 호출)                  │  │
│  │  연동 서비스  │    └──────────────────────────────────────────────┘  │
│  │   :8004      │                                                       │
│  └──────────────┘                                                       │
│                                                                         │
│  ┌───────────────────────────────────────────────────────────────────┐ │
│  │  Service F                                                        │ │
│  │  컨테이너 이미지 취약점 스캔 (Trivy CLI 기반)    :8005             │ │
│  └───────────────────────────────────────────────────────────────────┘ │
│                                                                         │
│  ┌───────────────────────────────────────────────────────────────────┐ │
│  │                        Service E                                  │ │
│  │         관리자 UI (FastAPI + Jinja2 + AdminLTE 3.x)               │ │
│  │                          :8080                                    │ │
│  └───────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘

외부 연동:
  - GitHub API / GitLab API         →  Service A
  - CVE List V5 GitHub (git clone)  →  Service B (초기/증분 수집)
  - OSV.dev API (QueryBatch)        →  Service C (PURL 기반 취약점 매핑)
  - deps.dev API                    →  Service A (전이 의존성 수집)
  - Docker Hub / ghcr.io / GitLab Registry / Harbor  →  Service F
  - OpenAI / Claude API             →  Service D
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
- **Dockerfile `FROM` 절 자동 파싱** → Service F Base Image 자동 등록 연동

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
| Container | Dockerfile | — | Service F 연동 |

---

### Service B: CVE 수집 서비스 (`vnd-cve-sync`) ← v4.0 전면 재설계

| 항목 | 내용 |
|------|------|
| 역할 | CVE List V5 GitHub에서 CVE 취약점 정보를 수집하여 DB에 저장 (NVD 대체) |
| 트리거 | 초기 전체 수집(git clone) + 매일 야간 증분 업데이트(daily delta ZIP) |
| 포트 | 8002 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx, GitPython |

**v4.0 핵심 변경: NVD API 완전 제거 → CVE List V5 GitHub 전환**

| 항목 | v3.0 (NVD) | v4.0 (CVE List V5) |
|------|-----------|------------------|
| 수집 방식 | NVD REST API v2.0 | GitHub git clone + daily delta ZIP |
| Rate Limit | API Key 없음: 6초 대기 / Key 있음: 0.6초 대기 | 제한 없음 (공개 git 저장소) |
| API Key | 필요 (선택) | 불필요 |
| 초기 수집 | 25만+ CVE, 연도별 페이징 배치 | `git clone https://github.com/CVEProject/cvelistV5` |
| 증분 수집 | lastModStartDate 파라미터 기반 | daily delta ZIP 다운로드 및 파싱 |
| CVSS 데이터 | NVD 자체 제공 | CVE List V5 내장 CVSS v3.1/v4.0 |

**주요 기능:**

- **초기 전체 수집**: CVE List V5 GitHub 저장소 git clone → JSON 파일 파싱 → DB 저장
  - 저장소 경로: `https://github.com/CVEProject/cvelistV5`
  - JSON 구조: `cves/{year}/CVE-YYYY-NNNNN.json`
  - 수집 완료 시 git commit hash 기록 (재시작 시 복원 기준점)
- **증분 수집**: 매일 야간 daily delta ZIP 다운로드 및 파싱
  - URL: `https://github.com/CVEProject/cvelistV5/releases/download/latest/delta.zip`
  - `git pull` 방식 또는 delta ZIP 중 선택 적용
- **CVSS 보강 fallback 체계**:
  1. CVE List V5 내장 CVSS v3.1/v4.0 (우선)
  2. OSV.dev severity (Service C 연동 시 보강)
  3. None (없는 경우)
- CVE ID, 설명, CVSS Score, CWE 정보 저장
- NVD API Key 관리 불필요 → API Key 설정 항목 제거

---

### Service C: 취약점 도출 서비스 (`vnd-analyzer`) ← v4.0 매핑 엔진 교체

| 항목 | 내용 |
|------|------|
| 역할 | Service A의 라이브러리 정보와 Service B의 CVE 정보를 매핑하여 취약점 도출 |
| 트리거 | Service A/B 데이터 변경 이벤트 또는 수동 실행 |
| 포트 | 8003 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |

**v4.0 핵심 변경: CPE 기반 매핑 → OSV.dev QueryBatch (PURL 기반)**

| 항목 | v3.0 (CPE 기반) | v4.0 (OSV.dev) |
|------|---------------|----------------|
| 매핑 방식 | CPE URI 변환 + 버전 범위 비교 | OSV.dev QueryBatch API (PURL 배치 요청) |
| 배치 크기 | — | 최대 1000개/요청 |
| API 비용 | 자체 구현 | 무료 공개 API |
| 정확도 | CPE 변환 오류 위험 | PURL 직접 매핑 (높은 정확도) |

**OSV.dev QueryBatch API:**

```
POST https://api.osv.dev/v1/querybatch
Content-Type: application/json

{
  "queries": [
    { "package": { "purl": "pkg:pypi/requests@2.31.0" } },
    { "package": { "purl": "pkg:npm/lodash@4.17.20" } },
    ...
  ]
}
```

**주요 기능:**

- **PURL 배치 요청**: 프로젝트 라이브러리 목록 → PURL 생성 → OSV.dev QueryBatch (1000개 단위)
- **취약점 결과 저장**: OSV ID + 연관 CVE ID + 영향 라이브러리 + 버전 범위
- **CVSS 보강**: OSV severity 정보로 CVE List V5 CVSS 미제공 CVE 보완
- **Service D(LLM Agent) 연동**: 취약점 조치법 자동 생성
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
- CVE ID 기준 응답 캐싱 (TTL 기본 7일)
- API Key 관리 연동 (Service E)
- 조치법 응답 구조화 (마크다운 형식)

---

### Service E: 관리자 UI 서비스 (`vnd-admin`) ← v4.0 UI 프레임워크 교체

| 항목 | 내용 |
|------|------|
| 역할 | 전체 시스템 관리 및 모니터링 UI 제공 |
| 포트 | 8080 |
| 기술 스택 | Python 3.12, FastAPI + Jinja2 (SSR), AdminLTE 3.x (Bootstrap 5 기반) |

**v4.0 핵심 변경: React 18 + Vite → FastAPI + Jinja2 + AdminLTE 3**

| 항목 | v3.0 (React) | v4.0 (AdminLTE 3) |
|------|-------------|------------------|
| 렌더링 방식 | SPA (Client-side) | SSR (Server-side, Jinja2) |
| 빌드 도구 | Vite 6 | 불필요 (CDN/정적 파일) |
| UI 프레임워크 | 자체 구성 | AdminLTE 3.x (Bootstrap 5) |
| 포트 구성 | Backend: 8080 + Frontend: 3000 | 단일 포트: 8080 |
| 테이블 | React Query + 자체 구현 | DataTables (서버사이드 페이징) |
| 차트 | Recharts | Chart.js |
| 마크다운 렌더링 | react-markdown | marked.js |

**주요 페이지 구성:**

| 페이지 | 경로 | 설명 |
|--------|------|------|
| 로그인 | `/login` | JWT 인증 |
| 대시보드 | `/` | 취약점 현황 요약 (Chart.js) |
| 프로젝트 목록 | `/projects` | 목록/검색/분석 실행 (DataTables) |
| 프로젝트 상세 | `/projects/{id}` | 상세 + 라이브러리 + 취약점 요약 |
| 프로젝트 등록/수정 | `/projects/new`, `/projects/{id}/edit` | CRUD |
| API Key 관리 | `/api-keys` | Key 목록/등록/수정/삭제 |
| 취약점 목록 | `/vulnerabilities` | 전체 취약점 목록 (DataTables) |
| 취약점 상세 | `/vulnerabilities/{id}` | 상세 + LLM조치법(marked.js) + 관리자조치법 |
| CVE 목록 | `/cve` | CVE 전체 목록 조회/검색 (DataTables) |
| CVE 상세 | `/cve/{cve_id}` | CVE 상세 + LLM 조치법 + 관리자 조치법 |
| CVE 동기화 현황 | `/cve-sync` | CVE List V5 수집 이력 및 수동 동기화 |
| **이미지 목록** | `/images` | 컨테이너 이미지 목록 (신규) |
| **이미지 상세** | `/images/{id}` | 이미지 취약점 상세 (신규) |
| 사용자 관리 | `/users` | 사용자/권한 관리 |
| 감사 로그 | `/audit-logs` | 시스템 감사 로그 |
| **알림 관리** | `/notifications` | 긴급 Push 알림 발송/이력 (신규) |

---

### Service F: 컨테이너 이미지 취약점 스캔 서비스 (`vnd-image-scanner`) ← v4.0 신규

| 항목 | 내용 |
|------|------|
| 역할 | Trivy CLI 기반으로 컨테이너 이미지 취약점 스캔 |
| 트리거 | 수동 스캔 실행 / Service A Dockerfile 파싱 시 자동 등록 / 스케줄 스캔 |
| 포트 | 8005 |
| 기술 스택 | Python 3.12, FastAPI, subprocess (Trivy CLI 호출), APScheduler |

**주요 기능:**

- **Trivy CLI 기반 스캔**: Base Image(ubuntu/alpine 등) + Application Docker Image 통합 스캔
- **지원 레지스트리**:
  - Docker Hub (public/private)
  - GitHub Container Registry (ghcr.io)
  - GitLab Registry
  - Harbor (사내 프라이빗 레지스트리)
  - 레지스트리 인증 정보 AES-256 암호화 저장
- **Dockerfile `FROM` 절 연동**: Service A가 Dockerfile 파싱 시 Base Image를 자동 등록
- **스캔 결과 저장**: 이미지별 취약점 목록, 심각도, 수정 버전 정보
- **스케줄 스캔**: 등록된 이미지 주기적 재스캔 (APScheduler)

**지원 스캔 대상:**

| 스캔 대상 | 설명 |
|----------|------|
| OS 패키지 | ubuntu, debian, alpine, centos 등 Base Image OS 패키지 |
| 언어 패키지 | Python pip, Node.js npm, Java jar/war, Go binary 등 |
| 설정 취약점 | Dockerfile 보안 설정 미흡 (Trivy misconfiguration 스캔) |

---

## 4. 요구사항 정의

### 4.1 Service A 요구사항

#### REQ-A-001: 형상관리 저장소 연동
- GitHub / GitLab Personal Access Token 및 OAuth 인증 지원
- Public / Private 저장소 모두 지원 (401/403 시 토큰 없이 재시도 fallback)
- 브랜치 지정 가능 (기본: main/master)

#### REQ-A-002: 의존성 파일 파싱 및 전이 의존성 수집

| 언어 | 파일 | ecosystem 값 | 전이 수집 |
|------|------|------------|---------|
| Python | requirements.txt, pyproject.toml, Pipfile, setup.py | `pypi` | ✅ deps.dev |
| Node.js | package.json, package-lock.json, yarn.lock | `npm` | ✅ deps.dev |
| Java (Maven) | pom.xml | `maven` | ✅ deps.dev |
| Java (Gradle) | build.gradle, build.gradle.kts | `gradle` | ✅ deps.dev (MAVEN 시스템) |
| Go | go.mod, go.sum | `go` | ✅ deps.dev |
| Ruby | Gemfile, Gemfile.lock | `gem` | ✅ deps.dev (RUBYGEMS 시스템) |
| .NET | *.csproj, Directory.Packages.props | `nuget` | ✅ deps.dev |

#### REQ-A-003: 라이브러리 정보 저장
- 직접 선언 의존성: 파싱 파일에서 추출 (ecosystem 정확한 값 저장)
- 전이 의존성: deps.dev API로 재귀 수집 (최대 5단계)
- 계층 구조: `library_dependencies` 테이블 (Adjacency List)
- flat / hierarchy 두 가지 API 응답 형식 제공

#### REQ-A-004: 변경 감지 및 증분 저장
- Webhook 수신 (GitHub/GitLab push 이벤트), HMAC-SHA256 서명 검증
- 폴링 방식 백업 (Webhook 미설정 시, 기본 1시간 주기)
- 스냅샷 이력 관리 (commit hash 기준)

#### REQ-A-005: 재분석 수동 트리거
- Service E 관리자 화면에서 재분석 버튼 제공

#### REQ-A-006: Dockerfile FROM 절 파싱 (신규)
- 저장소 내 Dockerfile 탐지 및 `FROM` 절 파싱
- Base Image 정보(이미지명, 태그) 추출 → Service F 이미지 자동 등록 API 호출

---

### 4.2 Service B 요구사항 (v4.0 전면 개정)

#### REQ-B-001: CVE List V5 초기 전체 수집 (NVD 대체)
- CVE List V5 GitHub 저장소 git clone
  - URL: `https://github.com/CVEProject/cvelistV5`
  - JSON 파일 구조: `cves/{year}/{range}/CVE-YYYY-NNNNN.json`
- 수집 완료 후 git commit hash 기록 (재시작 시 복원 기준점)
- 예상 데이터: 약 25만+ CVE 항목

#### REQ-B-002: 야간 증분 업데이트
- 기본 실행: 매일 02:00 KST
- daily delta ZIP 다운로드 및 파싱
  - URL: `https://github.com/CVEProject/cvelistV5/releases/download/latest/delta.zip`
- 또는 `git pull` 방식으로 변경 파일만 파싱
- 실패 시 최대 3회 재시도, 동기화 이력 저장

#### REQ-B-003: CVE 데이터 저장
- CVE ID, 설명(영문)
- CVSS v3.1/v4.0 Score 및 Vector (CVE List V5 내장 우선)
- 심각도 (Critical/High/Medium/Low/None)
- CWE(Common Weakness Enumeration) 정보
- 참조 URL, 공개일, 수정일
- **CPE 정보 비저장** (OSV.dev PURL 기반 매핑으로 대체)

#### REQ-B-004: Rate Limit 없음
- GitHub git clone/pull 기반 → NVD API Rate Limit 완전 제거
- NVD API Key 설정 항목 불필요

---

### 4.3 Service C 요구사항 (v4.0 매핑 엔진 개정)

#### REQ-C-001: OSV.dev QueryBatch 기반 취약점 매핑
- 프로젝트 라이브러리 목록 → PURL 생성
- OSV.dev QueryBatch API 배치 요청 (최대 1000개/요청)
- OSV ID → 연관 CVE ID 매핑
- 영향 받는 버전 범위 파싱 및 저장

#### REQ-C-002: CVSS 보강
- CVE List V5 내장 CVSS v3.1/v4.0 우선 적용
- OSV.dev severity 정보로 미제공 CVE 보강
- 최종 fallback: None

#### REQ-C-003: 취약점 도출 트리거
- Service A 신규 라이브러리 정보 저장 완료 시
- Service B CVE 업데이트 완료 시
- 관리자 수동 실행 시 (Service E)

#### REQ-C-004: LLM 조치법 생성
- CVE 정보 + 라이브러리 정보를 Service D로 전달
- 동일 CVE 조치법 캐싱

#### REQ-C-005: 취약점 결과 저장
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

### 4.5 Service E 요구사항 (v4.0 UI 개정)

#### REQ-E-001: 프로젝트 관리

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-001-1 | 형상관리 Config 관리 | GitHub/GitLab 연결 정보 설정 |
| REQ-E-001-2 | 권한 관리 | 사용자별 프로젝트 접근 권한 설정 (역할 기반) |
| REQ-E-001-3 | 분석 실행 관리 | Service A/C 수동 실행/중지/이력 조회 |
| REQ-E-001-4 | 프로젝트 목록 조회 | 등록된 프로젝트 목록 (DataTables 서버사이드 페이징) |
| REQ-E-001-5 | 프로젝트 상세 조회 | 프로젝트 정보 + 라이브러리 목록 + 취약점 요약 |
| REQ-E-001-6 | 프로젝트 등록/수정/삭제 | CRUD 기능 |
| REQ-E-001-7 | 편의 기능 | 수동 의존성 수집/취약점 분석 트리거, 분석 이력 조회 |

#### REQ-E-002: API Key 관리

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-002-1 | LLM API Config 관리 | LLM 제공자 선택, 모델 설정, API Key 관리 |
| REQ-E-002-2 | GitHub/GitLab Token 관리 | 형상관리 인증 토큰 관리 |
| REQ-E-002-3 | 레지스트리 인증 관리 | 컨테이너 레지스트리 인증 정보 관리 (Service F 연동) |
| REQ-E-002-4 | Key 목록/상세 화면 | 등록된 Key 목록 조회 (Key 값 마스킹 처리) |

#### REQ-E-003: 취약점 관리 (프로젝트 기반)

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-003-1 | 프로젝트별 취약점 조회 | 프로젝트 선택 후 취약점 목록 조회 |
| REQ-E-003-2 | 취약점 목록/상세 조회 | CVE ID, 심각도, 상태, 담당자 등 표시 |
| REQ-E-003-3 | LLM 분석 정보 확인 | 취약점 상세에서 LLM 생성 조치법 표시 (marked.js 렌더링) |
| REQ-E-003-4 | 조치 일정 관리 | 상태(검출/조치예정/조치중/조치완료) 및 예정일 관리 |
| REQ-E-003-5 | 담당자 지정 관리 | 취약점별 담당자 지정/변경 |
| REQ-E-003-6 | 관리자 조치법 등록 | LLM 조치법 외 관리자 직접 조치법 등록/수정 |
| REQ-E-003-7 | 통합 조치법 조회 | 상세 조회 시 LLM 조치법 + 관리자 조치법 통합 표시 |
| REQ-E-003-8 | 조치 승인/반려 | 거버닝 파트의 조치 진행상황 승인/반려 의견 등록 |

#### REQ-E-004: CVE 데이터 관리 (독립 조회, v4.0 개정)

> Service B에서 수집한 CVE List V5 원본 데이터를 프로젝트와 무관하게 독립적으로 조회하고, CVE 단위로 조치법을 등록·관리하는 기능.

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-004-1 | CVE 목록 조회 | 수집한 전체 CVE 목록 조회 (검색/필터/페이징) |
| REQ-E-004-2 | CVE 검색 및 필터 | CVE ID, 키워드, 심각도, CVSS Score 범위, 공개일 기간 필터 |
| REQ-E-004-3 | CVE 상세 조회 | CVE 기본 정보(설명, CVSS, CWE, 참조 URL) 표시 |
| REQ-E-004-4 | CVE 조치법 등록 | CVE 단위로 관리자 조치법 등록/수정/삭제 |
| REQ-E-004-5 | CVE 조치법 조회 | LLM 생성 조치법 + 관리자 등록 조치법 통합 표시 |
| REQ-E-004-6 | CVE 동기화 현황 | CVE List V5 수집 이력(마지막 동기화 시간, 수집 건수) 조회 |
| REQ-E-004-7 | 수동 동기화 트리거 | CVE List V5 전체/증분 동기화 수동 실행 |
| REQ-E-004-8 | CVE-프로젝트 연관 조회 | CVE가 영향을 미치는 등록된 프로젝트 목록 역방향 조회 |

#### REQ-E-005: 컨테이너 이미지 관리 (신규)

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-005-1 | 이미지 목록 조회 | 등록된 컨테이너 이미지 목록 조회 |
| REQ-E-005-2 | 이미지 등록/수정/삭제 | 이미지명, 태그, 레지스트리 정보 CRUD |
| REQ-E-005-3 | 스캔 실행 | 이미지 취약점 스캔 수동 실행 (Service F 호출) |
| REQ-E-005-4 | 스캔 결과 조회 | 이미지별 취약점 목록, 심각도, 수정 버전 표시 |
| REQ-E-005-5 | 스캔 이력 조회 | 이미지별 스캔 이력 및 취약점 변화 추이 |
| REQ-E-005-6 | 레지스트리 관리 | Docker Hub / ghcr.io / GitLab Registry / Harbor 인증 설정 |

#### REQ-E-006: 긴급 Push 알림 관리 (신규)

| 기능 ID | 기능명 | 설명 |
|---------|--------|------|
| REQ-E-006-1 | 알림 발송 | 거버닝 파트가 긴급 Push 알림 작성 및 발송 |
| REQ-E-006-2 | 발송 대상 선택 | 전체 / 특정 AP 파트 / 특정 사용자 선택 |
| REQ-E-006-3 | 알림 이력 조회 | 발송된 알림 목록 및 수신 확인 현황 |
| REQ-E-006-4 | 알림 수신 확인 | AP 파트가 수신 알림을 확인 처리 (읽음 처리) |
| REQ-E-006-5 | 미확인 알림 배지 | 로그인 후 헤더에 미확인 알림 건수 표시 |

---

### 4.6 Service F 요구사항 (신규)

#### REQ-F-001: 컨테이너 이미지 스캔
- Trivy CLI 기반 스캔 (subprocess 호출)
- Base Image 및 Application Docker Image 통합 스캔
- 스캔 결과: CVE ID, 패키지명, 버전, 심각도, 수정 버전

#### REQ-F-002: 레지스트리 지원
- Docker Hub (public/private)
- GitHub Container Registry (ghcr.io)
- GitLab Registry
- Harbor (사내 프라이빗)
- 레지스트리 인증 정보 AES-256 암호화 저장

#### REQ-F-003: 자동 등록 연동
- Service A Dockerfile `FROM` 절 파싱 시 Base Image 자동 등록 API 수신
- 자동 등록된 이미지 초기 스캔 실행

#### REQ-F-004: 스케줄 스캔
- 등록된 이미지 주기적 재스캔 (APScheduler, 기본 주 1회)
- 스캔 이력 저장 (시작/완료/실패 시간, 발견 취약점 수)

---

### 4.7 비기능 요구사항

| 항목 | 목표 |
|------|------|
| CVE 초기 전체 수집 | 24시간 이내 완료 |
| 취약점 도출 분석 | 프로젝트당 5분 이내 |
| 이미지 스캔 | 이미지당 10분 이내 |
| 관리자 UI 페이지 로딩 | 3초 이내 |
| API Key/레지스트리 인증 저장 | AES-256 또는 Fernet 암호화 |
| JWT 인증 | 관리자 UI 접근 시 필수 |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 |
| 기동 방식 | Docker Compose 단일 명령 기동 |
| 로그 | JSON 형식 구조화 로그, 헬스체크 엔드포인트 |

---

## 5. 데이터베이스 설계

### 5.1 DB 전략

| 환경 | DB | 비고 |
|------|-----|------|
| 개발/로컬 | SQLite | 파일 기반, 설치 불필요 |
| 운영 | PostgreSQL | Docker 컨테이너 또는 외부 RDS |

ORM: SQLAlchemy 2.x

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

[CVE 취약점 관련 — v4.0 개정]
cve_entries               - CVE 기본 정보 (ID, 설명, CVSS Score) — CVE List V5 기반
cve_admin_notes           - CVE 단위 관리자 조치법 (프로젝트 무관 독립 관리)
cve_sync_history          - CVE List V5 동기화 이력 (구: nvd_sync_history)

[취약점 도출 관련 — v4.0 개정]
vulnerability_results     - 도출된 취약점 결과 (OSV.dev QueryBatch 기반)
vulnerability_llm_advice  - LLM이 생성한 조치법
vulnerability_admin_notes - 관리자가 등록한 조치법 (프로젝트 취약점 기반)
vulnerability_actions     - 취약점 조치 일정/상태 관리

[컨테이너 이미지 관련 — v4.0 신규]
image_registries          - 컨테이너 레지스트리 설정 (인증 정보 암호화)
container_images          - 등록된 컨테이너 이미지 목록
image_scan_history        - 이미지 스캔 이력
image_vulnerabilities     - 이미지 스캔 취약점 결과

[알림 관련 — v4.0 신규]
push_notifications        - 긴급 Push 알림 발송 기록
notification_reads        - 알림 수신 확인 기록 (사용자별 읽음 처리)

[공통 관련]
api_keys                  - API Key 통합 관리 (암호화 저장)
users                     - 사용자 정보
user_roles                - 사용자 권한 관리 (AP / 거버닝 / 관리 파트)
audit_logs                - 시스템 감사 로그
```

### 5.3 주요 신규 테이블 정의 (v4.0)

#### image_registries

```python
ImageRegistry:
    id: int
    name: str                  # 레지스트리 표시명
    type: str                  # dockerhub / ghcr / gitlab / harbor
    url: str                   # 레지스트리 URL (Harbor의 경우)
    username: str              # 인증 사용자명
    password_encrypted: str    # AES-256 암호화된 패스워드/토큰
    is_active: bool
    created_at: datetime
    updated_at: datetime
```

#### container_images

```python
ContainerImage:
    id: int
    registry_id: int           # 연관 레지스트리 ID
    image_name: str            # 이미지명 (예: ubuntu, myapp/backend)
    tag: str                   # 이미지 태그 (예: 22.04, latest)
    full_ref: str              # 전체 이미지 참조 (예: docker.io/ubuntu:22.04)
    source_type: str           # manual / auto (Dockerfile FROM 자동 등록)
    source_project_id: int     # 자동 등록 시 소스 프로젝트 ID
    last_scanned_at: datetime
    created_at: datetime
```

#### image_scan_history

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

#### image_vulnerabilities

```python
ImageVulnerability:
    id: int
    scan_id: int               # 연관 스캔 이력 ID
    image_id: int
    cve_id: str                # CVE ID
    package_name: str          # 취약한 패키지명
    installed_version: str     # 현재 설치된 버전
    fixed_version: str         # 수정된 버전 (없으면 None)
    severity: str              # CRITICAL/HIGH/MEDIUM/LOW/UNKNOWN
    target: str                # 스캔 대상 (OS/패키지 유형)
```

#### push_notifications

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

#### notification_reads

```python
NotificationRead:
    id: int
    notification_id: int       # 연관 알림 ID
    user_id: int               # 수신 사용자 ID
    read_at: datetime          # 읽은 시각 (NULL = 미확인)
    acknowledged_at: datetime  # 확인 처리 시각 (NULL = 미처리)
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
                     → Dockerfile FROM 파싱 → Service F Base Image 자동 등록
                     → DB 저장 → Service C 트리거 알림

[CVE 업데이트 흐름 — v4.0]
스케줄러(매일 02:00) → Service B → CVE List V5 GitHub delta ZIP 다운로드
                    → JSON 파싱 → DB 저장 → Service C 트리거 알림

[취약점 도출 흐름 — v4.0]
Service C → Service A DB 조회 (라이브러리 목록)
         → PURL 생성 → OSV.dev QueryBatch API (1000개 단위)
         → 취약점 매핑 → CVE List V5 CVSS 보강
         → Service D 호출 (LLM 조치법 생성)
         → 결과 DB 저장

[이미지 스캔 흐름 — v4.0 신규]
Service E (수동 스캔) 또는 스케줄러 → Service F
→ Trivy CLI 실행 (subprocess)
→ 스캔 결과 파싱 → image_vulnerabilities DB 저장

[관리자 UI 흐름 — v4.0]
Service E (Jinja2 SSR) → FastAPI Backend API
→ 각 서비스 DB 조회/조작
→ DataTables 서버사이드 페이징 응답

[긴급 Push 알림 흐름 — v4.0 신규]
거버닝 파트 → Service E (알림 작성/발송)
→ push_notifications DB 저장
→ notification_reads 레코드 생성 (대상 사용자별)
→ AP 파트 로그인 시 미확인 알림 배지 표시
→ AP 파트 확인 처리 → acknowledged_at 업데이트
```

---

## 7. 보안 설계

| 항목 | 내용 |
|------|------|
| API 인증 | JWT 토큰 기반 인증 (Service E 로그인) |
| API Key 저장 | AES-256 또는 Fernet 암호화 저장 |
| 레지스트리 인증 저장 | AES-256 암호화 저장 |
| 서비스 간 통신 | 내부 Docker 네트워크 (외부 노출 최소화) |
| Webhook 검증 | GitHub/GitLab Webhook Secret HMAC-SHA256 서명 검증 |
| 감사 로그 | 주요 작업(등록/수정/삭제/분석 실행/알림 발송) 로그 저장 |
| HTTPS | 운영 환경 지원 |
| 역할 기반 접근 제어 | AP / 거버닝 / 관리 파트 권한 분리 (JWT claim 기반) |

---

## 8. 역할별 권한 체계

### 8.1 AP 파트 (개발팀 담당자)

본인 파트에 속한 프로젝트에 한하여 취약점 현황 확인 및 조치 수행.

| 기능 영역 | 기능 | 권한 |
|----------|------|------|
| **대시보드** | 본인 파트 범위 취약점 현황 대시보드 접근 | ✅ 허용 |
| **프로젝트** | 본인 파트 프로젝트 목록/상세 조회 | ✅ 허용 |
| **프로젝트** | 의존성 수집 수동 실행 (본인 파트 프로젝트만) | ✅ 허용 |
| **프로젝트** | 취약점 분석 수동 실행 (본인 파트 프로젝트만) | ✅ 허용 |
| **프로젝트** | 프로젝트 등록/수정/삭제 | ❌ 불가 (관리 파트만) |
| **라이브러리** | 라이브러리 목록 조회 | ✅ 허용 |
| **라이브러리** | 라이브러리 목록 엑셀 다운로드 | ✅ 허용 |
| **취약점** | 본인 파트 프로젝트 취약점 목록/상세 조회 | ✅ 허용 |
| **취약점** | 취약점 담당자 지정 (본인 파트 내) | ✅ 허용 |
| **취약점** | 조치 상태 변경 (본인 파트 프로젝트) | ✅ 허용 |
| **취약점** | 조치 예정일 설정 | ✅ 허용 |
| **취약점** | 관리자 조치법 등록/수정 | ✅ 허용 |
| **취약점** | 관리자 조치법 삭제 | ❌ 불가 (관리 파트만) |
| **취약점** | LLM 조치법 생성 요청 | ❌ 불가 (거버닝/관리 파트만) |
| **CVE** | CVE 목록/상세 조회 | ✅ 허용 (읽기 전용) |
| **CVE** | CVE 관리자 조치법 등록/수정/삭제 | ❌ 불가 |
| **이미지** | 컨테이너 이미지 취약점 조회 (본인 파트) | ✅ 허용 |
| **이미지** | 이미지 스캔 실행 | ❌ 불가 (거버닝/관리 파트만) |
| **알림** | 긴급 Push 알림 수신 및 확인 처리 | ✅ 허용 |
| **알림** | 긴급 Push 알림 발송 | ❌ 불가 |
| **시스템** | 사용자/API Key/시스템 설정 관리 | ❌ 불가 |

### 8.2 거버닝 파트 (보안 담당자)

전체 시스템 취약점 현황 모니터링, 조치 승인/반려, 긴급 알림 발송.

| 기능 영역 | 기능 | 권한 |
|----------|------|------|
| **대시보드** | 전체 취약점 현황 대시보드 접근 | ✅ 허용 |
| **프로젝트** | 전체 프로젝트 목록/상세 조회 | ✅ 허용 |
| **프로젝트** | 의존성 수집 / 취약점 분석 수동 실행 (전체) | ✅ 허용 |
| **프로젝트** | 프로젝트 등록/수정/삭제 | ❌ 불가 (관리 파트만) |
| **라이브러리** | 전체 라이브러리 목록 조회 및 엑셀 다운로드 | ✅ 허용 |
| **취약점** | 전체 취약점 목록/상세 조회 | ✅ 허용 |
| **취약점** | 담당자 지정 (전체 프로젝트) | ✅ 허용 |
| **취약점** | 조치 상태 변경 (전체 프로젝트) | ✅ 허용 |
| **취약점** | 관리자 조치법 등록/수정 | ✅ 허용 |
| **취약점** | 관리자 조치법 삭제 | ❌ 불가 (관리 파트만) |
| **취약점** | LLM 조치법 생성 요청 | ✅ 허용 |
| **취약점** | AP 조치 진행상황 승인/반려 의견 등록 | ✅ 허용 |
| **취약점** | 조치 완료 2차 검증 | 🔲 도입 여부 추가 검토 필요 |
| **CVE** | CVE 목록/상세 조회 | ✅ 허용 |
| **CVE** | CVE 관리자 조치법 등록/수정 | ✅ 허용 |
| **CVE** | CVE 관리자 조치법 삭제 | ❌ 불가 (관리 파트만) |
| **CVE** | CVE 동기화 수동 실행 | ✅ 허용 |
| **이미지** | 전체 이미지 취약점 조회 | ✅ 허용 |
| **이미지** | 이미지 스캔 실행 | ✅ 허용 |
| **알림** | 긴급 Push 알림 발송 (대상: 전체 / 특정 파트 / 특정 사용자) | ✅ 허용 |
| **알림** | 알림 발송 이력 추적 조회 | ✅ 허용 |
| **알림** | 수신 확인 현황 조회 | ✅ 허용 |
| **시스템** | 사용자/API Key/시스템 설정 관리 | ❌ 불가 |

### 8.3 관리 파트 (시스템 관리자)

시스템 전체 관리 권한. 이하 관리 파트 전용 기능을 명세함.

| 기능 영역 | 기능 | 권한 |
|----------|------|------|
| **전체 기능** | 거버닝 파트 모든 기능 포함 | ✅ 허용 |
| **사용자** | 사용자 등록/수정/삭제/역할 지정 (CRUD) | ✅ 허용 (관리 파트 전용) |
| **프로젝트** | 프로젝트 등록/수정/삭제 | ✅ 허용 (관리 파트 전용) |
| **API Key** | LLM API Key 등록/수정/삭제 | ✅ 허용 (관리 파트 전용) |
| **API Key** | GitHub/GitLab Token 등록/수정/삭제 | ✅ 허용 (관리 파트 전용) |
| **레지스트리** | 컨테이너 레지스트리 등록/수정/삭제 | ✅ 허용 (관리 파트 전용) |
| **CVE** | CVE List V5 동기화 실행 | ✅ 허용 (관리 파트 전용) |
| **조치법** | 관리자 조치법 삭제 (취약점 + CVE 단위 모두) | ✅ 허용 (관리 파트 전용) |
| **감사 로그** | 시스템 전체 감사 로그 조회 | ✅ 허용 (관리 파트 전용) |
| **시스템 파라미터** | 스케줄 주기, 스캔 설정 등 시스템 파라미터 설정 | ✅ 허용 (관리 파트 전용) |

---

## 9. 긴급 Push 알림 기능 설계

### 9.1 기능 개요

거버닝 파트가 긴급 취약점 발견 등 중요 상황 발생 시 AP 파트 담당자에게 즉시 Push 알림을 발송하고, AP 파트는 알림을 수신하여 확인 처리하는 기능.

### 9.2 발송 흐름

```
1. 거버닝 파트가 Service E 알림 발송 화면에서 알림 작성
   - 제목, 내용 (마크다운), 발송 대상(전체/파트/사용자), 우선순위 설정

2. Service E Backend → push_notifications 테이블 INSERT
   - sender_id, target_type, target_ids, priority, created_at, sent_at 저장

3. 대상 사용자별 notification_reads 레코드 생성
   - 각 수신 대상 user_id에 대해 read_at = NULL, acknowledged_at = NULL로 생성

4. AP 파트 사용자가 로그인 또는 페이지 접속 시
   - Service E가 미확인 알림 수 조회 (acknowledged_at IS NULL)
   - AdminLTE 헤더 알림 배지에 미확인 건수 표시

5. AP 파트 사용자가 알림 클릭 시
   - notification_reads.read_at 업데이트 (읽음 처리)
   - 알림 상세 내용 표시 (marked.js 마크다운 렌더링)

6. AP 파트 사용자가 알림 확인 완료 처리
   - notification_reads.acknowledged_at 업데이트
   - 미확인 알림 배지 카운트 감소

7. 거버닝 파트가 알림 이력 화면에서 수신 확인 현황 조회
   - 발송한 알림별 전체 수신자 / 읽음 수 / 확인 완료 수 통계 표시
```

### 9.3 알림 관련 API

| Method | Path | 설명 | 접근 권한 |
|--------|------|------|----------|
| POST | /api/v1/notifications | 알림 발송 | 거버닝/관리 파트 |
| GET | /api/v1/notifications | 발송 이력 목록 | 거버닝/관리 파트 |
| GET | /api/v1/notifications/{id} | 알림 상세 + 수신 현황 | 거버닝/관리 파트 |
| GET | /api/v1/notifications/my | 내 수신 알림 목록 | 전체 사용자 |
| GET | /api/v1/notifications/my/unread-count | 미확인 알림 수 | 전체 사용자 |
| PATCH | /api/v1/notifications/{id}/read | 읽음 처리 | 전체 사용자 |
| PATCH | /api/v1/notifications/{id}/acknowledge | 확인 완료 처리 | AP 파트 |

### 9.4 UI 구성

**알림 발송 화면 (`/notifications/new`)** — 거버닝/관리 파트만 접근:
- 제목 입력
- 내용 입력 (마크다운 에디터 + 미리보기)
- 발송 대상 선택 (전체 / AP 파트 선택 / 개별 사용자 선택)
- 우선순위 선택 (긴급 / 일반)
- 발송 버튼

**알림 이력 화면 (`/notifications`)** — 거버닝/관리 파트만 접근:
- 발송한 알림 목록 (DataTables)
- 알림별 전체 수신자 수 / 읽음 수 / 확인 완료 수 표시
- 상세 클릭 시 수신자별 읽음/확인 현황 표시

**내 알림 수신함 (`/notifications/my`)** — 전체 사용자 접근:
- 수신된 알림 목록
- 읽음/미읽음 상태 표시
- 확인 완료 처리 버튼

**헤더 알림 배지** — AdminLTE 기본 알림 아이콘 활용:
- 미확인 알림 건수 실시간 표시 (페이지 접속 시 조회)
- 클릭 시 알림 목록 드롭다운 표시

---

## 10. 개발 Task 상세

### 10.1 전체 디렉토리 구조

```
vnd-check/
├── docs/
│   ├── architecture.md
│   ├── requirements.md
│   ├── dev-tasks.md
│   ├── transitive-dependency-design.md
│   └── dev-plan-integrated-v4.md          # 본 문서
├── common/
│   ├── models/
│   │   └── library.py                     # LibraryDependency 포함
│   ├── schemas/
│   └── utils/
│       └── hash.py                        # generate_purl() gradle 매핑 포함
├── service-a-collector/
├── service-b-cve-sync/                    # 구: service-b-nvd-sync
├── service-c-analyzer/
├── service-d-llm-agent/
├── service-e-admin/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── templates/                     # Jinja2 HTML 템플릿
│   │   │   ├── base.html                  # AdminLTE 3 기본 레이아웃
│   │   │   ├── dashboard.html
│   │   │   ├── projects/
│   │   │   ├── vulnerabilities/
│   │   │   ├── cve/
│   │   │   ├── images/                    # 신규
│   │   │   ├── notifications/             # 신규
│   │   │   └── ...
│   │   └── static/
│   │       ├── adminlte/                  # AdminLTE 3 정적 파일
│   │       ├── plugins/                   # DataTables, Chart.js, marked.js
│   │       └── custom/                    # 커스텀 CSS/JS
│   └── Dockerfile
├── service-f-image-scanner/               # 신규
│   ├── app/
│   │   ├── main.py
│   │   ├── api/v1/
│   │   │   ├── images.py
│   │   │   ├── registries.py
│   │   │   └── scans.py
│   │   ├── services/
│   │   │   ├── trivy_service.py           # Trivy CLI subprocess 호출
│   │   │   ├── registry_service.py        # 레지스트리 인증 관리
│   │   │   └── scheduler_service.py
│   │   └── models/
│   ├── requirements.txt
│   └── Dockerfile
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
- 공통 테이블 DDL 작성 (5.2 전체 테이블 구조 기준)
  - `cve_sync_history` (구: `nvd_sync_history`)로 명칭 변경
  - `cve_cpe_matches` 테이블 제거 (OSV.dev 기반 매핑으로 대체)
  - `image_registries`, `container_images`, `image_scan_history`, `image_vulnerabilities` 신규 추가
  - `push_notifications`, `notification_reads` 신규 추가

산출물: `common/models/*.py`, `alembic/` 설정

#### TASK-0-003: Docker Compose 기본 설정

```yaml
version: '3.9'
services:
  vnd-collector:       # Service A - 포트 8001
  vnd-cve-sync:        # Service B - 포트 8002 (구: vnd-nvd-sync)
  vnd-analyzer:        # Service C - 포트 8003
  vnd-llm-agent:       # Service D - 포트 8004
  vnd-admin:           # Service E - 포트 8080 (단일 포트, SSR)
  vnd-image-scanner:   # Service F - 포트 8005 (신규)

volumes:
  vnd-db-data:         # SQLite DB 파일 공유 볼륨

networks:
  vnd-internal:        # 서비스 간 내부 통신
```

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
│   │   ├── github_service.py       # 401/403 fallback 포함
│   │   ├── gitlab_service.py
│   │   ├── parser_service.py
│   │   ├── collector_service.py    # 전이 의존성 + Dockerfile 파싱 포함
│   │   └── deps_dev_client.py      # deps.dev API 클라이언트
│   ├── parsers/
│   │   ├── base_parser.py
│   │   ├── python_parser.py
│   │   ├── nodejs_parser.py
│   │   ├── java_parser.py          # gradle ecosystem 분리 완료
│   │   ├── go_ruby_parser.py
│   │   ├── dotnet_parser.py
│   │   └── dockerfile_parser.py    # 신규: FROM 절 파싱
│   ├── models/
│   └── schemas/
├── requirements.txt
└── Dockerfile
```

#### TASK-A-002: Dockerfile 파서 구현 (신규)

**작업 내용**: `dockerfile_parser.py`

```python
# 파싱 대상: Dockerfile, Dockerfile.*
# 추출 항목: FROM 절의 이미지명 + 태그 + 다이제스트
# 멀티스테이지 빌드 지원 (FROM ... AS ... 형태 포함)

# 예시 입력:
# FROM ubuntu:22.04
# FROM python:3.12-slim AS builder
# FROM gcr.io/distroless/python3:latest

# 출력 형식:
{
    "image_name": "ubuntu",
    "tag": "22.04",
    "full_ref": "ubuntu:22.04",
    "registry": "docker.io",
    "stage": None  # AS 이후 스테이지명
}
```

Service F 이미지 자동 등록 API 호출 연동.

#### TASK-A-003: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | /api/v1/projects | 프로젝트 목록 |
| POST | /api/v1/projects | 프로젝트 등록 |
| GET | /api/v1/projects/{id} | 프로젝트 상세 |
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

### Phase 2: Service B — CVE 수집 서비스 (v4.0 전면 재설계)

#### TASK-B-001: FastAPI 프로젝트 초기화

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

#### TASK-B-002: CVE List V5 GitHub 클라이언트 구현

**작업 내용**: `cve_list_v5_client.py`

```python
# 초기 전체 수집
# git clone https://github.com/CVEProject/cvelistV5 /data/cvelistV5
# JSON 파일 재귀 탐색: /data/cvelistV5/cves/**/*.json

# 증분 수집
# delta ZIP 다운로드:
# GET https://github.com/CVEProject/cvelistV5/releases/download/latest/delta.zip
# ZIP 내 변경 파일만 파싱

# CVE JSON 구조 파싱:
# cveId, descriptions, metrics (cvssV3_1, cvssV4_0), weaknesses, references
```

#### TASK-B-003: CVE 데이터 파싱 및 저장

저장 데이터:

```python
CVEEntry:
    cve_id: str              # CVE-2024-XXXXX
    description: str         # 취약점 설명 (영문)
    cvss_v3_score: float     # CVSS v3.1 Score (CVE List V5 내장)
    cvss_v3_vector: str      # CVSS v3.1 Vector String
    cvss_v4_score: float     # CVSS v4.0 Score (있는 경우)
    cvss_v4_vector: str      # CVSS v4.0 Vector String
    severity: str            # CRITICAL/HIGH/MEDIUM/LOW/NONE
    published_date: datetime
    last_modified_date: datetime
    cwe_ids: list[str]       # CWE-XXX
    reference_urls: list[str]
    source: str              # "cvelist_v5" 고정
```

#### TASK-B-004: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/sync/full | 전체 CVE List V5 동기화 트리거 |
| POST | /api/v1/sync/incremental | 증분 동기화 트리거 (delta ZIP) |
| GET | /api/v1/sync/history | 동기화 이력 조회 |
| GET | /api/v1/cves | CVE 목록 조회 (검색/필터) |
| GET | /api/v1/cves/{cve_id} | CVE 상세 조회 |
| GET | /health | 헬스체크 |

---

### Phase 3: Service C — 취약점 도출 서비스 (v4.0 매핑 엔진 교체)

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
│   │   ├── osv_client.py          # 신규: OSV.dev QueryBatch 클라이언트
│   │   ├── purl_generator.py      # 신규: PURL 생성 유틸리티
│   │   ├── cvss_enricher.py       # 신규: CVSS 보강 로직
│   │   ├── llm_client.py
│   │   └── collector_client.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### TASK-C-002: OSV.dev QueryBatch 클라이언트 구현

**작업 내용**: `osv_client.py`

```python
# POST https://api.osv.dev/v1/querybatch
# 배치 크기: 최대 1000개/요청
# 입력: PURL 목록
# 출력: OSV ID 목록 + 연관 CVE ID + 영향 받는 버전 범위

import httpx

async def query_batch(purls: list[str]) -> dict:
    queries = [{"package": {"purl": purl}} for purl in purls]
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.osv.dev/v1/querybatch",
            json={"queries": queries},
            timeout=60.0
        )
    return response.json()
```

#### TASK-C-003: PURL 생성 유틸리티

**작업 내용**: `purl_generator.py`

```python
# 라이브러리 정보 → PURL 생성
# ecosystem 별 PURL 타입 매핑:
ECOSYSTEM_PURL_MAP = {
    "pypi":   "pypi",
    "npm":    "npm",
    "maven":  "maven",
    "gradle": "maven",  # Gradle 패키지 PURL 타입은 maven
    "go":     "golang",
    "gem":    "gem",
    "nuget":  "nuget",
}

# 예시:
# requests@2.31.0 (pypi) → pkg:pypi/requests@2.31.0
# spring-boot:3.2.0 (gradle) → pkg:maven/org.springframework.boot/spring-boot@3.2.0
```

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
| POST | /api/v1/vulnerabilities/{id}/approve | 조치 승인 의견 등록 |
| POST | /api/v1/vulnerabilities/{id}/reject | 조치 반려 의견 등록 |
| GET | /health | 헬스체크 |

---

### Phase 4: Service D — LLM Agent 연동 서비스

#### TASK-D-001: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/advice | 취약점 조치법 생성 |
| GET | /api/v1/advice/{cve_id} | 캐시된 조치법 조회 |
| DELETE | /api/v1/advice/{cve_id}/cache | 캐시 삭제 |
| GET | /api/v1/providers | 사용 가능한 LLM 제공자 목록 |
| GET | /health | 헬스체크 |

---

### Phase 5: Service E — 관리자 UI 서비스 (v4.0 AdminLTE 3)

#### TASK-E-001: FastAPI + Jinja2 + AdminLTE 3 초기화

**AdminLTE 3 기본 설정:**

```html
<!-- base.html 핵심 CDN 구성 -->
<!-- Bootstrap 5 (AdminLTE 3 의존) -->
<link rel="stylesheet" href="/static/adminlte/css/adminlte.min.css">
<!-- DataTables -->
<link rel="stylesheet" href="/static/plugins/datatables-bs5/css/dataTables.bootstrap5.min.css">
<!-- Chart.js -->
<script src="/static/plugins/chart.js/Chart.min.js"></script>
<!-- marked.js (마크다운 렌더링) -->
<script src="/static/plugins/marked/marked.min.js"></script>
<!-- AdminLTE JS -->
<script src="/static/adminlte/js/adminlte.min.js"></script>
<!-- DataTables JS -->
<script src="/static/plugins/datatables/jquery.dataTables.min.js"></script>
```

**FastAPI Jinja2 설정:**

```python
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

app = FastAPI()
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

@app.get("/projects")
async def projects_page(request: Request):
    return templates.TemplateResponse("projects/list.html", {"request": request})
```

#### TASK-E-002: 주요 화면 구현

**대시보드 (`/`):**
- Chart.js 기반 심각도별 취약점 현황 도넛 차트
- 최근 발견된 취약점 목록 (DataTables)
- 프로젝트별 취약점 현황 바 차트
- 미확인 긴급 알림 배지

**프로젝트 목록 (`/projects`):**
- DataTables 서버사이드 페이징
- 📦 의존성 수집 / 🔒 취약점 분석 버튼
- 분석 상태 배지 (3초 주기 폴링)
- 📋 라이브러리 결과 팝업 (Flat + Hierarchy 탭, 엑셀 다운로드)

**취약점 상세 (`/vulnerabilities/{id}`):**
- CVE 기본 정보 표
- LLM 조치법 탭 (marked.js 마크다운 렌더링)
- 관리자 조치법 탭 (CRUD)
- 조치 일정/담당자 관리
- 승인/반려 의견 등록 폼 (거버닝/관리 파트만 표시)

**이미지 목록 (`/images`):**
- DataTables 서버사이드 페이징
- 이미지별 최근 스캔 상태 / 심각도 현황
- 스캔 실행 버튼

**이미지 상세 (`/images/{id}`):**
- 이미지 기본 정보 (이미지명, 태그, 레지스트리, 소스)
- 최근 스캔 취약점 목록 (DataTables)
- 스캔 이력 테이블
- 재스캔 버튼

#### TASK-E-003: Service E Backend API

**취약점 관련 추가 API (v4.0):**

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
| GET | /api/v1/images | 이미지 목록 |
| POST | /api/v1/images | 이미지 등록 |
| GET | /api/v1/images/{id} | 이미지 상세 |
| DELETE | /api/v1/images/{id} | 이미지 삭제 |
| POST | /api/v1/images/{id}/scan | 이미지 스캔 실행 |
| GET | /api/v1/images/{id}/vulnerabilities | 이미지 취약점 목록 |
| GET | /api/v1/images/{id}/history | 이미지 스캔 이력 |
| GET | /api/v1/registries | 레지스트리 목록 |
| POST | /api/v1/registries | 레지스트리 등록 |
| PUT | /api/v1/registries/{id} | 레지스트리 수정 |
| DELETE | /api/v1/registries/{id} | 레지스트리 삭제 |
| POST | /api/v1/notifications | 알림 발송 |
| GET | /api/v1/notifications | 발송 이력 목록 |
| GET | /api/v1/notifications/{id} | 알림 상세 + 수신 현황 |
| GET | /api/v1/notifications/my | 내 수신 알림 목록 |
| GET | /api/v1/notifications/my/unread-count | 미확인 알림 수 |
| PATCH | /api/v1/notifications/{id}/read | 읽음 처리 |
| PATCH | /api/v1/notifications/{id}/acknowledge | 확인 완료 처리 |

---

### Phase 6: Service F — 컨테이너 이미지 취약점 스캔 서비스 (신규)

#### TASK-F-001: FastAPI 프로젝트 초기화

```
service-f-image-scanner/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── api/v1/
│   │   ├── images.py          # 이미지 CRUD + 스캔 실행
│   │   ├── registries.py      # 레지스트리 관리
│   │   └── scans.py           # 스캔 이력/결과 조회
│   ├── services/
│   │   ├── trivy_service.py   # Trivy CLI 실행
│   │   ├── registry_service.py # 레지스트리 인증 관리
│   │   └── scheduler_service.py
│   └── models/
├── requirements.txt
└── Dockerfile
```

#### TASK-F-002: Trivy CLI 연동 모듈

**작업 내용**: `trivy_service.py`

```python
import subprocess
import json

async def scan_image(full_ref: str, registry_auth: dict | None = None) -> dict:
    """Trivy CLI를 subprocess로 실행하여 이미지 스캔"""
    cmd = [
        "trivy", "image",
        "--format", "json",
        "--quiet",
        full_ref
    ]
    if registry_auth:
        # 환경변수로 레지스트리 인증 정보 전달
        env = {
            "TRIVY_USERNAME": registry_auth["username"],
            "TRIVY_PASSWORD": registry_auth["password"],
        }
    
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return json.loads(result.stdout)
```

**Trivy 스캔 결과 파싱:**

```python
# Trivy JSON 결과 → image_vulnerabilities 테이블 저장
# Results[].Vulnerabilities[] 순회
# 저장: VulnerabilityID (CVE ID), PkgName, InstalledVersion, FixedVersion, Severity, Target
```

#### TASK-F-003: 레지스트리 인증 관리

**작업 내용**: `registry_service.py`

- AES-256 암호화/복호화 (cryptography 라이브러리)
- 레지스트리 타입별 인증 방식:
  - Docker Hub: username/password 또는 token
  - ghcr.io: GitHub Personal Access Token
  - GitLab Registry: GitLab Personal Access Token
  - Harbor: username/password

#### TASK-F-004: REST API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| POST | /api/v1/images | 이미지 등록 |
| GET | /api/v1/images | 이미지 목록 |
| GET | /api/v1/images/{id} | 이미지 상세 |
| DELETE | /api/v1/images/{id} | 이미지 삭제 |
| POST | /api/v1/images/{id}/scan | 이미지 스캔 실행 |
| GET | /api/v1/images/{id}/vulnerabilities | 취약점 목록 |
| GET | /api/v1/images/{id}/history | 스캔 이력 |
| POST | /api/v1/images/auto-register | Service A Dockerfile 파싱 연동 자동 등록 |
| POST | /api/v1/registries | 레지스트리 등록 |
| GET | /api/v1/registries | 레지스트리 목록 |
| PUT | /api/v1/registries/{id} | 레지스트리 수정 |
| DELETE | /api/v1/registries/{id} | 레지스트리 삭제 |
| POST | /api/v1/registries/{id}/test | 레지스트리 연결 테스트 |
| GET | /health | 헬스체크 |

---

### Phase 7: 통합 및 Docker 설정

#### TASK-G-001: Docker Compose 통합

**.env.example 주요 항목 (v4.0 개정):**

```
# DB 설정
DATABASE_URL=sqlite:///./vnd.db

# Service 포트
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

# CVE List V5 설정 (v4.0)
CVE_LIST_V5_REPO_URL=https://github.com/CVEProject/cvelistV5
CVE_LIST_V5_LOCAL_PATH=/data/cvelistV5
CVE_SYNC_SCHEDULE=0 2 * * *    # 매일 02:00

# OSV.dev 설정 (v4.0)
OSV_API_URL=https://api.osv.dev/v1
OSV_BATCH_SIZE=1000

# Trivy 설정 (v4.0)
TRIVY_PATH=/usr/local/bin/trivy
IMAGE_SCAN_SCHEDULE=0 3 * * 0   # 매주 일요일 03:00

# ⚠️ 제거된 항목 (v4.0)
# NVD_API_KEY=  ← NVD 제거로 불필요
```

---

## 11. 전이 의존성 수집 설계

### 11.1 deps.dev API 활용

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

### 11.2 ecosystem → deps.dev system 매핑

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

### 11.3 전이 의존성 수집 흐름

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

---

## 12. 배포 구조

```
Docker Compose 서비스 구성:

vnd-collector      (Service A) ── 포트 8001
vnd-cve-sync       (Service B) ── 포트 8002  [구: vnd-nvd-sync]
vnd-analyzer       (Service C) ── 포트 8003
vnd-llm-agent      (Service D) ── 포트 8004
vnd-admin          (Service E) ── 포트 8080  [단일 포트, SSR]
vnd-image-scanner  (Service F) ── 포트 8005  [신규]

공유 볼륨:
  vnd-db-data          : SQLite DB 파일
  vnd-cve-data         : CVE List V5 git clone 데이터 (/data/cvelistV5)

내부 네트워크: vnd-internal
```

---

## 13. 기술 스택 및 라이브러리 버전

### 13.1 공통 기술 스택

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

### 13.2 Admin UI 기술 스택 (v4.0 변경)

| 구분 | 기술 | 버전 | 비고 |
|------|------|------|------|
| 템플릿 엔진 | Jinja2 | 3.x | FastAPI 통합 |
| UI 프레임워크 | AdminLTE | 3.x | Bootstrap 5 기반 |
| CSS 프레임워크 | Bootstrap | 5.x | AdminLTE 내장 |
| 테이블 | DataTables | 최신 | 서버사이드 페이징 |
| 차트 | Chart.js | 최신 | 대시보드 차트 |
| 마크다운 | marked.js | 최신 | LLM 조치법 렌더링 |
| ~~React~~ | ~~제거~~ | — | v4.0에서 제거 |
| ~~Vite~~ | ~~제거~~ | — | v4.0에서 제거 |

### 13.3 Service F 기술 스택 (v4.0 신규)

| 구분 | 기술 | 버전 |
|------|------|------|
| 스캐너 | Trivy CLI | 최신 안정 버전 |
| 암호화 | cryptography | 44.0.0 |

### 13.4 전체 라이브러리 버전 목록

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
| gitpython | 3.1.44 | Git 연동 (CVE List V5 clone 포함) |
| jinja2 | 3.x | HTML 템플릿 (SSR) |
| openai | 1.59.x | OpenAI API |
| anthropic | 0.42.x | Anthropic API |
| packaging | 24.2 | 버전 파싱 |
| tomllib | (표준) | TOML 파싱 |

---

## 14. 개발 우선순위 및 일정

| 단계 | 내용 | 예상 기간 | 비고 |
|------|------|-----------|------|
| Phase 0 | 기반 구조 설정 | 1일 | DB 모델 v4.0 적용 포함 |
| Phase 1 | Service A 구현 (전이 의존성 + Dockerfile 파서) | 4일 | — |
| Phase 2 | Service B 구현 (CVE List V5 전환) | 3일 | NVD 대비 1일 추가 |
| Phase 3 | Service C 구현 (OSV.dev QueryBatch 전환) | 3일 | — |
| Phase 4 | Service D 구현 | 2일 | — |
| Phase 5 | Service E 구현 (AdminLTE 3 SSR + 신규 화면) | 7일 | 이미지/알림 화면 포함 |
| Phase 6 | Service F 구현 (Trivy 스캐너) | 3일 | 신규 |
| Phase 7 | 통합 및 테스트 | 3일 | — |
| **합계** | | **약 26일** | |

> v3.0 대비 6일 증가: Service B CVE List V5 전환(+1일), Service E 신규 화면(+1일), Service F 신규(+3일), 통합 테스트(+1일)

---

## 15. 구현 이력

### IMPL-2026-02-19-001: 분석 버튼 분리 및 상태 표시

**배경**: 프로젝트 관리 화면에서 의존성 수집과 취약점 분석이 단일 버튼으로 묶여 있어 혼동 발생

**구현 내용**:
- **📦 의존성** 버튼: Service A (`POST /api/v1/projects/{id}/analyze`) 호출
- **🔒 취약점** 버튼: Service C (`POST /api/v1/analyze`) 호출
- **분석 상태 배지**: 최신 스냅샷 상태를 3초 주기 폴링으로 실시간 표시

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

## 16. 향후 확장 고려사항

### 16.1 기능 확장

| 항목 | 설명 | 우선순위 |
|------|------|---------|
| 취약 노드 하이라이트 | Hierarchy View에서 CVE 발견 라이브러리 빨간색 표시 | 높음 |
| 역추적 API | `/libraries/{lib_id}/dependents` (취약 라이브러리 → 직접 의존성 경로) | 높음 |
| 조치 완료 2차 검증 | 거버닝 파트의 AP 조치 완료 2차 확인 기능 | 검토 중 |
| 이미지 스캔 비교 | 이전 스캔 대비 신규/해결된 취약점 diff 표시 | 중간 |
| 이메일 알림 | 신규 Critical/High 취약점 발견 시 이메일 알림 | 중간 |
| 조치 예정일 알림 | 조치 예정일 초과 시 담당자 Push 알림 | 중간 |
| 보고서 기능 | 프로젝트별 취약점 현황 보고서 (PDF/Excel) | 중간 |
| False Positive 관리 | 오탐 취약점 제외 처리 및 이력 관리 | 중간 |
| SBOM 출력 | CycloneDX 또는 SPDX 형식 SBOM 파일 생성/다운로드 | 낮음 |

### 16.2 아키텍처 확장

| 항목 | 설명 |
|------|------|
| 멀티 테넌시 | 조직/팀별 프로젝트 격리 |
| 메시지 큐 | 서비스 간 비동기 이벤트에 Redis / Kafka 도입 |
| DB 전환 | SQLite → PostgreSQL 무중단 전환 |
| 스케일 아웃 | 각 서비스 독립 컨테이너 스케일링 |
| Microsoft Entra ID | SSO 인증 통합 (Azure AD 기반) |

### 16.3 보안 강화

| 항목 | 설명 |
|------|------|
| HTTPS | 운영 환경 TLS/SSL 적용 |
| API Rate Limiting | LLM API 호출 제한 관리 |
| 헬스체크 | 각 서비스 `/health` 엔드포인트 모니터링 연동 |
| 이미지 레지스트리 MFA | 레지스트리 인증 다중 인증 지원 |

---

*본 문서는 v4.0 기준으로 작성되었으며, 이후 변경사항은 구현 이력 섹션에 추가 기록합니다.*
