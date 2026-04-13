# VND-Check: MSA 소스코드 취약점 분석 시스템

GitHub/GitLab 저장소에서 사용 중인 라이브러리를 자동 수집하고, NVD(National Vulnerability Database)의 최신 CVE 정보와 매핑하여 취약점을 도출·관리하는 MSA 기반 자동화 시스템입니다.

---

## 서비스 구성

| 서비스 | 디렉토리 | 설명 | 포트 |
|--------|----------|------|------|
| **Service A** `vnd-collector` | `service-a-collector/` | GitHub/GitLab 저장소 수집 + 라이브러리 파싱 | 8001 |
| **Service B** `vnd-nvd-sync` | `service-b-nvd-sync/` | NVD CVE 전체/증분 수집 (야간 스케줄러) | 8002 |
| **Service C** `vnd-analyzer` | `service-c-analyzer/` | 라이브러리-CVE 매핑 취약점 도출 | 8003 |
| **Service D** `vnd-llm-agent` | `service-d-llm-agent/` | OpenAI/Claude LLM 조치법 생성 API | 8004 |
| **Service E API** `vnd-admin-api` | `service-e-admin/backend/` | 관리자 REST API | 8080 |
| **Service E UI** `vnd-admin-ui` | `service-e-admin/frontend/` | 관리자 React UI | 3000 |

---

## 사전 요구사항

| 도구 | 버전 | 용도 |
|------|------|------|
| Docker + Docker Compose | 최신 | 전체 서비스 컨테이너 실행 |
| Python | 3.12+ | 백엔드 로컬 개발 |
| uv | 최신 | Python 패키지 관리 ([설치](https://docs.astral.sh/uv/getting-started/installation/)) |
| Node.js | 20+ | Frontend 로컬 개발 |

---

## 환경 설정

```cmd
copy .env.example .env
```

`.env` 파일에서 반드시 설정해야 할 항목:

| 변수 | 설명 | 예시 |
|------|------|------|
| `SECRET_KEY` | JWT 서명 키 (32자 이상 랜덤 문자열) | `openssl rand -hex 32` |
| `ENCRYPTION_KEY` | API Key 암호화 키 (정확히 32바이트) | `change-this-32-byte-encryption!!` |
| `ADMIN_PASSWORD` | 관리자 초기 비밀번호 | `MySecurePass123!` |
| `NVD_API_KEY` | NVD API Key ([발급](https://nvd.nist.gov/developers/request-an-api-key)) | 선택사항 |
| `OPENAI_API_KEY` | OpenAI API Key | LLM 사용 시 필수 |
| `GITHUB_TOKEN` | GitHub Personal Access Token | Private 저장소 접근 시 필요 |

---

## 실행 방법

### 방법 1: Docker Compose (권장)

```cmd
:: 전체 서비스 빌드 및 실행
docker-compose up -d --build

:: 특정 서비스만 실행
docker-compose up -d --build vnd-collector

:: 로그 확인
docker-compose logs -f vnd-collector

:: 전체 중지
docker-compose down
```

> **주의**: build context가 루트(`.`)이므로 반드시 `vnd-chechk/` 루트 디렉토리에서 실행해야 합니다.

### 방법 2: 로컬 개발 (uv)

모든 백엔드 서비스는 `PYTHONPATH`를 루트로 설정해야 `common` 모듈을 인식합니다.

```cmd
:: 공통 환경변수 설정 (모든 서비스 공통)
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
```

#### Service A - 형상관리 수집 (포트 8001)
```cmd
cd service-a-collector
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
uv run uvicorn app.main:app --reload --port 8001
```

#### Service B - NVD CVE 수집 (포트 8002)
```cmd
cd service-b-nvd-sync
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
uv run uvicorn app.main:app --reload --port 8002
```

#### Service C - 취약점 분석 (포트 8003)
```cmd
cd service-c-analyzer
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
uv run uvicorn app.main:app --reload --port 8003
```

#### Service D - LLM Agent (포트 8004)
```cmd
cd service-d-llm-agent
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
uv run uvicorn app.main:app --reload --port 8004
```

#### Service E Backend - 관리자 API (포트 8080)
```cmd
cd service-e-admin\backend
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
uv run uvicorn app.main:app --reload --port 8080
```

#### Service E Frontend - 관리자 UI (포트 3000)
```cmd
cd service-e-admin\frontend
npm install        :: 최초 1회
npm run dev        :: 개발 서버 시작
```

> Frontend는 Node.js 기반으로 `uv`가 아닌 `npm`으로 실행합니다.

---

## 헬스체크

```cmd
curl http://localhost:8001/health   :: Service A
curl http://localhost:8002/health   :: Service B
curl http://localhost:8003/health   :: Service C
curl http://localhost:8004/health   :: Service D
curl http://localhost:8080/health   :: Service E API
```

---

## API 문서

각 서비스 실행 후 Swagger UI에서 API 명세를 확인할 수 있습니다.

| 서비스 | Swagger UI |
|--------|-----------|
| Service A | http://localhost:8001/docs |
| Service B | http://localhost:8002/docs |
| Service C | http://localhost:8003/docs |
| Service D | http://localhost:8004/docs |
| Service E API | http://localhost:8080/docs |

---

## 관리자 UI

브라우저에서 **http://localhost:3000** 접속

| 항목 | 값 |
|------|----|
| 아이디 | `admin` |
| 비밀번호 | `.env`의 `ADMIN_PASSWORD` 값 |

### 주요 기능
- **대시보드**: 취약점 현황 통계, NVD 동기화 상태
- **CVE 관리**: CVE 검색/필터, 상세 정보, 관리자 조치법 등록
- **취약점 목록**: 프로젝트별 취약점, 상태 변경, LLM 조치법 요청
- **NVD Sync**: 수동 동기화 트리거, 이력 조회
- **프로젝트 관리**: GitHub/GitLab 저장소 등록, 분석 실행
- **API Key 관리**: GitHub/GitLab/NVD API Key 암호화 저장

---

## 서비스 간 의존 관계

```
Service A (수집) ──→ Service C (분석) ──→ Service D (LLM)
Service B (NVD)  ──→ Service C (분석)
Service E API ──→ Service A/B/C/D (조회 및 트리거)
Service E UI ──→ Service E API
```

---

## 트러블슈팅

### `ModuleNotFoundError: No module named 'app'`
서비스 디렉토리(예: `service-a-collector/`)에서 실행해야 합니다.
```cmd
cd service-a-collector   ← 반드시 서비스 디렉토리에서 실행
uv run uvicorn app.main:app ...
```

### `ModuleNotFoundError: No module named 'common'`
`PYTHONPATH`를 루트 디렉토리로 설정해야 합니다.
```cmd
set PYTHONPATH=d:\develop\workspace\devspace\vnd-chechk
```

### `ValueError: password cannot be longer than 72 bytes`
`passlib`과 Python 3.13 호환성 문제입니다. `bcrypt`를 직접 사용하도록 수정되어 있으므로 최신 코드를 사용하세요.

### SQLAlchemy `Mapped[]` 어노테이션 에러
`common/database.py`의 `Base` 클래스에 `__allow_unmapped__ = True`가 설정되어 있어야 합니다.

---

## 기술 스택

| 분류 | 기술 |
|------|------|
| 언어 | Python 3.12, TypeScript |
| Backend Framework | FastAPI 0.115.x |
| ORM | SQLAlchemy 2.0.x |
| DB (개발) | SQLite |
| DB (운영) | PostgreSQL |
| 스케줄러 | APScheduler 3.10.x |
| LLM | OpenAI GPT-4o-mini, Anthropic Claude |
| Frontend | React 18 + Vite 6 |
| 컨테이너 | Docker Compose |
| 패키지 관리 | uv (Python), npm (Node.js) |

---

## 문서

- [아키텍처 정의](docs/architecture.md)
- [요구사항 정의](docs/requirements.md)
- [개발 Task 상세](docs/dev-tasks.md)
