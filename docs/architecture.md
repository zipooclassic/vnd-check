# MSA 소스코드 취약점 분석 시스템 - 아키텍처 정의

> 작성일: 2026-02-18  
> 버전: v1.0

---

## 1. 시스템 개요

소프트웨어 프로젝트의 소스코드 형상관리 저장소(GitHub/GitLab)에서 사용 중인 라이브러리를 자동 수집하고, NVD(National Vulnerability Database)의 최신 취약점 정보와 매핑하여 취약점을 도출·관리하는 MSA 기반 자동화 시스템입니다.

---

## 2. 전체 시스템 아키텍처

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Docker Compose Network                        │
│                                                                     │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────┐  │
│  │  Service A   │    │  Service B   │    │      Service C       │  │
│  │ 형상관리 수집 │    │ NVD 취약점   │    │    취약점 도출·저장   │  │
│  │   서비스     │    │  수집 서비스  │    │      서비스          │  │
│  │  :8001       │    │  :8002       │    │      :8003           │  │
│  └──────┬───────┘    └──────┬───────┘    └──────────┬───────────┘  │
│         │                   │                        │              │
│         └───────────────────┴──────────┬─────────────┘              │
│                                        │                            │
│                              ┌─────────▼──────────┐                │
│                              │    Local SQLite DB  │                │
│                              │  (→ PostgreSQL 전환) │                │
│                              └────────────────────┘                │
│                                                                     │
│  ┌──────────────┐    ┌──────────────────────────────────────────┐  │
│  │  Service D   │◄───│              Service C                   │  │
│  │ LLM Agent    │    │         (취약점 도출 시 호출)              │  │
│  │  연동 서비스  │    └──────────────────────────────────────────┘  │
│  │  :8004       │                                                   │
│  └──────────────┘                                                   │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                     Service E                                │  │
│  │              관리자 UI (Backend + Frontend)                   │  │
│  │                       :8080 / :3000                          │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘

외부 연동:
  - GitHub API / GitLab API  →  Service A
  - NVD API (nvd.nist.gov)   →  Service B
  - OpenAI / Claude API      →  Service D
```

---

## 3. 서비스별 역할 정의

### Service A: 형상관리 라이브러리 수집 서비스 (vnd-collector)

| 항목 | 내용 |
|------|------|
| 역할 | GitHub/GitLab 저장소에서 의존성 파일을 수집하여 라이브러리 정보를 DB에 저장 |
| 트리거 | Webhook 이벤트 또는 주기적 폴링 (push/merge 이벤트) |
| 포트 | 8001 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, GitPython |

**주요 기능:**
- GitHub/GitLab API를 통한 저장소 Clone/Pull
- 언어별 의존성 파일 파싱
  - Python: `requirements.txt`, `pyproject.toml`, `Pipfile`
  - Node.js: `package.json`, `package-lock.json`
  - Java: `pom.xml`, `build.gradle`
  - Go: `go.mod`
  - Ruby: `Gemfile`
- 전체 라이브러리 목록 추출 (직접 의존성 + 전이 의존성)
- 상위(직접) 라이브러리 구분 저장
- 라이브러리 해시키(Hash Key) 생성 및 저장
- 형상 변경 시점 감지 및 증분 저장

---

### Service B: NVD 취약점 수집 서비스 (vnd-nvd-sync)

| 항목 | 내용 |
|------|------|
| 역할 | NVD API에서 CVE 취약점 정보를 수집하여 DB에 저장 |
| 트리거 | 초기 전체 수집(페이징 배치) + 매일 야간 증분 업데이트 |
| 포트 | 8002 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |

**주요 기능:**
- NVD REST API v2.0 연동
- **전체 동기화 — 연도별 배치 페이징 (최신 연도→1999년 역순)**
  - 현재 연도부터 1999년까지 1년 단위로 쪼개어 순차 수집
  - 각 연도 배치 완료 시마다 DB 커밋 → 중단 후 재시작 시 최신 데이터부터 누적 보존
  - `last_sync_year` 컬럼으로 재개 지점 기록, 중단 시 이어서 수집 가능
- **증분 동기화 — 30일 청크 분할 수집**
  - 마지막 성공 시각 이후 `lastModified` 기준 변경분 수집
  - NVD API 최대 허용 범위(120일) 고려하여 30일 단위로 자동 분할
  - 이전 성공 이력 없으면 최근 7일 수집 (전체 동기화 진행 중 대비)
- CVE ID, CVSS Score, CPE 정보, 영향 받는 버전 범위 저장
- NVD API Key 관리 연동 (Service E)

**NVD API Rate Limit:**
- API Key 없음: 요청 간 6초 대기 (분당 ~10회)
- API Key 있음: 요청 간 0.6초 대기 (분당 ~50회)

---

### Service C: 취약점 도출 서비스 (vnd-analyzer)

| 항목 | 내용 |
|------|------|
| 역할 | Service A의 라이브러리 정보와 Service B의 CVE 정보를 매핑하여 취약점 도출 |
| 트리거 | Service A/B 데이터 변경 이벤트 또는 수동 실행 |
| 포트 | 8003 |
| 기술 스택 | Python 3.12, FastAPI, APScheduler, httpx |

**주요 기능:**
- CPE(Common Platform Enumeration) 기반 라이브러리-CVE 매핑
- 버전 범위 비교 알고리즘 (semver 기반)
- 취약점 도출 결과 저장
- Service D(LLM Agent)를 통한 취약점 조치법 자동 생성
- 분석 이력 버전 관리

---

### Service D: LLM Agent 연동 서비스 (vnd-llm-agent)

| 항목 | 내용 |
|------|------|
| 역할 | LLM API를 활용하여 취약점 조치법 생성 |
| 트리거 | Service C의 API 호출 |
| 포트 | 8004 |
| 기술 스택 | Python 3.12, FastAPI, openai, anthropic |

**주요 기능:**
- 다중 LLM 지원 (OpenAI GPT-4o, Anthropic Claude, 기타)
- 취약점 정보 기반 조치법 프롬프트 생성
- 응답 캐싱 (동일 CVE 재요청 방지)
- API Key 관리 연동 (Service E)
- 조치법 응답 구조화 (마크다운 형식)

---

### Service E: 관리자 UI 서비스 (vnd-admin)

| 항목 | 내용 |
|------|------|
| 역할 | 전체 시스템 관리 및 모니터링 UI 제공 |
| 포트 | Backend: 8080, Frontend: 3000 |
| 기술 스택 | Python 3.12, FastAPI (Backend), React 18 (Frontend) |

**주요 기능:**
- 프로젝트(형상관리) 등록/수정/삭제/조회
- API Key 통합 관리
- 취약점 현황 대시보드
- 취약점 상세 조회 및 조치 관리 (프로젝트 기반)
- **NVD CVE 데이터 독립 조회**: Service B 수집 CVE를 프로젝트와 무관하게 검색/조회
- **CVE 단위 조치법 관리**: CVE별 관리자 조치법 등록/수정/삭제 및 LLM 조치법 통합 조회
- **NVD 동기화 현황 모니터링**: 수집 이력 조회 및 수동 동기화 트리거

---

## 4. 데이터베이스 설계

### 4.1 DB 전략
- **개발/로컬**: SQLite (파일 기반, 설치 불필요)
- **운영**: PostgreSQL (Docker 컨테이너 또는 외부 RDS)
- ORM: SQLAlchemy 2.x (DB 추상화로 전환 용이)

### 4.2 주요 테이블 구조

```
[프로젝트 관련]
projects                  - 등록된 형상관리 프로젝트 목록
project_repositories      - 프로젝트별 저장소 정보 (GitHub/GitLab URL 등)
project_snapshots         - 형상 변경 시점별 스냅샷 이력

[라이브러리 관련]
libraries                 - 수집된 라이브러리 마스터 정보
project_libraries         - 프로젝트-라이브러리 매핑 (스냅샷별)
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
api_keys                  - API Key 통합 관리
users                     - 관리자 사용자 정보
user_roles                - 사용자 권한 관리
audit_logs                - 시스템 감사 로그
```

---

## 5. 서비스 간 통신

### 5.1 통신 방식
- **동기 통신**: REST API (FastAPI → httpx 클라이언트)
- **비동기 이벤트**: 내부 이벤트 큐 (초기: 단순 HTTP 콜백, 추후 Redis/Kafka 확장 고려)

### 5.2 API 통신 흐름

```
[형상 변경 감지 흐름]
GitHub/GitLab Webhook → Service A → DB 저장 → Service C 트리거 알림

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

## 6. 보안 설계

| 항목 | 내용 |
|------|------|
| API 인증 | JWT 토큰 기반 인증 (Service E 관리자 로그인) |
| API Key 저장 | 암호화 저장 (AES-256 또는 Fernet) |
| 서비스 간 통신 | 내부 Docker 네트워크 (외부 노출 최소화) |
| Webhook 검증 | GitHub/GitLab Webhook Secret 서명 검증 |
| 감사 로그 | 주요 작업(등록/수정/삭제/분석 실행) 로그 저장 |

---

## 7. 배포 구조 (Docker Compose)

```yaml
services:
  vnd-collector:    # Service A - 포트 8001
  vnd-nvd-sync:     # Service B - 포트 8002
  vnd-analyzer:     # Service C - 포트 8003
  vnd-llm-agent:    # Service D - 포트 8004
  vnd-admin-api:    # Service E Backend - 포트 8080
  vnd-admin-ui:     # Service E Frontend - 포트 3000
  vnd-db:           # SQLite 볼륨 마운트 (로컬) / PostgreSQL (운영)

networks:
  vnd-internal:     # 서비스 간 내부 통신 네트워크
```

---

## 8. 기술 스택 요약

| 구분 | 기술 | 버전 (2026-02 기준 최신 안전 버전) |
|------|------|--------------------------------------|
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

---

## 9. 추가 고려사항 (보완 항목)

### 9.1 누락/추가 필요 항목
1. **알림 기능**: 신규 취약점 발견 시 이메일/Slack 알림 (추후 확장)
2. **취약점 심각도 필터링**: CVSS Score 기준 Critical/High/Medium/Low 분류
3. **분석 이력 관리**: 동일 프로젝트의 시점별 취약점 변화 추적
4. **멀티 테넌시**: 조직/팀별 프로젝트 격리 (추후 확장)
5. **리포트 기능**: PDF/Excel 형식의 취약점 보고서 생성
6. **SBOM(Software Bill of Materials)**: 표준 SBOM 형식(CycloneDX/SPDX) 출력
7. **False Positive 관리**: 오탐 취약점 제외 처리 기능
8. **재분석 트리거**: 관리자가 수동으로 특정 프로젝트 재분석 실행
9. **API Rate Limiting**: NVD/LLM API 호출 제한 관리
10. **헬스체크 엔드포인트**: 각 서비스 상태 모니터링
