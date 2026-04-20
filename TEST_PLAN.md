# 테스트 계획서 (TEST_PLAN)

## 1. 개요

본 테스트 계획서는 VND-Check Phase 0-1 기반 구조(Foundation) 단계의 테스트 전략을 정의합니다. 프로젝트의 핵심 인프라(데이터베이스, 공통 모델, 서비스 연동)가 정상 작동하는지 검증하기 위한 단위 테스트, 통합 테스트, E2E 테스트를 포함합니다.

**테스트 대상**: Phase 0 기반 구조 완성 후 실행  
**환경**: Python 3.12, UV 가상환경, SQLite (개발)  
**목표 커버리지**: 단위 테스트 80%, 통합 테스트 70%

---

## 2. 테스트 범위

### 2.1 포함 범위
- **공통 모델 레이어** (`common/models/`): User, APIKey, AuditLog, Library, Repository, Vulnerability
- **데이터베이스 계층** (`common/database.py`): 연결, 마이그레이션, 세션 관리
- **공통 유틸리티** (`common/utils/`): 해시, 암호화, 로깅
- **서비스 A (수집기)** 헬스체크 및 기본 동작
- **Docker Compose** 환경 구성 및 서비스 시작

### 2.2 제외 범위
- `__init__.py` 파일
- `common/config.py` (설정값은 고정)
- 외부 API 통합 (NVD, OSV, GitHub, GitLab) - 스텁 처리
- 프론트엔드 테스트 (별도 계획)

---

## 3. 테스트 전략

### 3.1 단위 테스트 (Unit Test)
**목적**: 개별 모듈, 함수, 클래스의 정확성 검증

| 계층 | 테스트 대상 | 테스트 유형 |
|------|-----------|----------|
| 모델 | User, APIKey, AuditLog 등 ORM 모델 | 필드 검증, 관계 설정 |
| 유틸리티 | hash, crypto, logger | 함수 단위 동작 |
| DB | TimestampMixin, get_database_url() | 믹스인 동작, URL 변환 로직 |

**도구**: pytest + pytest-asyncio  
**작성 위치**: `tests/unit/`

### 3.2 통합 테스트 (Integration Test)
**목적**: 여러 계층/서비스 간 상호 동작 검증

| 시나리오 | 검증 내용 |
|--------|---------|
| DB 초기화 | init_db() 호출 시 모든 테이블 생성 확인 |
| 세션 관리 | AsyncSessionLocal로 DB 세션 획득/해제 |
| Docker Compose 시작 | 모든 서비스(A-E) 정상 시작 |
| Service A 헬스체크 | GET /health 응답 200, 정상 상태 반환 |

**도구**: pytest + docker-compose + pytest-docker  
**작성 위치**: `tests/integration/`

### 3.3 엔드-투-엔드 테스트 (E2E Test)
**목적**: 전체 시스템 흐름 검증

| 시나리오 | 검증 내용 |
|--------|---------|
| 사용자 생성 → 로그인 | User 테이블 CRUD, 인증 토큰 발급 |
| API Key 저장 → 조회 | 암호화/복호화 정상 동작 |
| 감사 로그 기록 | 사용자 액션 후 AuditLog 자동 생성 |

**도구**: pytest + HTTPClient (Service A와 통신)  
**작성 위치**: `tests/e2e/`

---

## 4. 테스트 케이스 상세

### 4.1 단위 테스트 케이스

| TC_ID | 유형 | 모듈 | 테스트 내용 | 기댓값 |
|-------|------|------|----------|-------|
| TC_U001 | Unit | common.models | User 객체 생성 (필드 검증) | username, email 고유성, role 기본값 DEVELOPER |
| TC_U002 | Unit | common.models | APIKey 객체 생성 | key_type 설정, encrypted_value 필수 |
| TC_U003 | Unit | common.models | AuditLog 객체 생성 | action, resource_type 필수, created_at 자동 할당 |
| TC_U004 | Unit | common.utils.hash | hash_password() | bcrypt 해시 생성, verify_password() 검증 성공 |
| TC_U005 | Unit | common.utils.crypto | encrypt() / decrypt() | 텍스트 암호화 후 원본과 일치 |
| TC_U006 | Unit | common.utils.logger | logger.info() | 로그 메시지 정상 기록 |
| TC_U007 | Unit | common.database | get_database_url() | SQLite 드라이버 변환 (sqlite+aiosqlite) |
| TC_U008 | Unit | common.database | TimestampMixin | created_at, updated_at 자동 할당 |

### 4.2 통합 테스트 케이스

| TC_ID | 유형 | 테스트 대상 | 테스트 내용 | 기댓값 |
|-------|------|----------|----------|-------|
| TC_I001 | Integration | common.database | init_db() 실행 | users, api_keys, audit_logs 등 8개 테이블 생성 |
| TC_I002 | Integration | common.database | AsyncSessionLocal 세션 | 세션 획득, 쿼리 실행, 자동 해제 |
| TC_I003 | Integration | docker-compose | docker-compose up -d | postgres, redis, service-a 등 모든 컨테이너 Running |
| TC_I004 | Integration | Service A | GET /health | Status Code 200, {"status": "healthy"} 응답 |
| TC_I005 | Integration | Service A | GET /api/v1/health | Detail 정보 포함, DB 연결 확인 |
| TC_I006 | Integration | ORM | User 생성 → 조회 | INSERT 후 SELECT로 동일 데이터 확인 |
| TC_I007 | Integration | ORM | APIKey 암호화 저장 → 조회 | 저장된 값은 암호화, 조회 시 복호화 |
| TC_I008 | Integration | ORM | 외래키 관계 | APIKey.creator → User 관계 검증 |

### 4.3 엔드-투-엔드 테스트 케이스

| TC_ID | 유형 | 테스트 시나리오 | 기댓값 |
|-------|------|--------------|-------|
| TC_E001 | E2E | 사용자 등록 (POST /auth/register) | Status 201, user_id 반환 |
| TC_E002 | E2E | 사용자 로그인 (POST /auth/login) | Status 200, access_token 반환 |
| TC_E003 | E2E | 인증 토큰 검증 (GET /api/v1/protected) | Authorization 헤더 필수, 토큰 검증 성공 |
| TC_E004 | E2E | API Key 추가 (POST /api/v1/api-keys) | 암호화되어 저장됨 |
| TC_E005 | E2E | API Key 조회 (GET /api/v1/api-keys/{id}) | 마스킹된 값 반환 (보안) |
| TC_E006 | E2E | 감사 로그 기록 확인 | 사용자 액션 후 audit_logs 테이블에 기록 |
| TC_E007 | E2E | 대량 데이터 CRUD (1000행) | 성능 저하 없음, 모든 쿼리 성공 |

---

## 5. 테스트 커버리지 목표

| 계층 | 목표 | 현황 |
|------|------|------|
| 단위 테스트 | 80% 이상 | TBD (Phase 1) |
| 통합 테스트 | 70% 이상 | TBD (Phase 1) |
| **전체** | **75% 이상** | **TBD** |

**제외 항목**:
- `__init__.py` (0 라인 코드)
- `common/config.py` (설정값 만으로 구성)
- 외부 API 호출 레이어 (스텁 사용)

**커버리지 측정**:
```bash
pytest --cov=common --cov=service-a-collector --cov-report=html
```

---

## 6. 테스트 환경 설정

### 6.1 개발 환경
```bash
# Python 3.12, UV 설치
uv venv venv --python 3.12
source venv/bin/activate

# 의존성 설치
uv pip install -r requirements.txt
uv pip install -r requirements-dev.txt (pytest, pytest-asyncio, pytest-cov)
```

### 6.2 테스트 데이터베이스
- **개발**: SQLite (vnd-test.db, 각 테스트마다 자동 생성/삭제)
- **통합**: PostgreSQL (docker-compose)
- **고립성**: 각 테스트는 독립적인 트랜잭션 사용

### 6.3 테스트 실행 명령어
```bash
# 단위 테스트만
pytest tests/unit/ -v

# 통합 테스트 (docker-compose 필요)
pytest tests/integration/ -v --docker-compose=docker-compose.yml

# 전체 테스트
pytest tests/ -v --cov=common --cov-report=term-missing

# E2E 테스트 (서비스 시작 후)
pytest tests/e2e/ -v -m "e2e"
```

---

## 7. 테스트 일정

| Phase | 날짜 | 활동 | 담당 |
|-------|------|------|------|
| Phase 0 | 2026-04-20 | 기반 구조 완성 | Backend Team |
| Phase 1 | 2026-04-21~04-25 | **TEST_PLAN 실행** (단위/통합 테스트) | Tester |
| Phase 1 | 2026-04-26~04-30 | E2E 테스트 + 커버리지 개선 | Tester |
| Phase 2 | 2026-05-01 이후 | 시스템 통합 및 성능 테스트 | QA Team |

---

## 8. 성공 기준

**Phase 0-1 테스트 완료 조건**:
1. ✅ 단위 테스트 커버리지 **80% 이상**
2. ✅ 통합 테스트 **모두 통과** (주요 시나리오)
3. ✅ E2E 테스트 **모두 통과** (사용자 흐름)
4. ✅ Docker Compose **정상 시작/종료**
5. ✅ 모든 테스트 리포트 작성 및 결과 분석

---

## 9. 위험도 및 대응

| 위험 | 영향도 | 대응 방안 |
|------|-------|---------|
| SQLite → PostgreSQL 마이그레이션 시 호환성 | 높음 | 통합 테스트에서 양쪽 DB 검증 |
| 비동기 DB 연결 문제 (asyncio 이벤트 루프) | 높음 | pytest-asyncio 사용, 격리된 이벤트 루프 |
| Docker Compose 서비스 간 네트워크 | 중간 | 헬스체크 및 재시도 로직 구현 |
| 암호화 키 관리 (ENCRYPT_KEY 환경변수) | 높음 | 테스트 전용 키 설정, .env.test 파일 |

---

## 10. 테스트 리포트 포함 항목

**매 테스트 실행 후 생성할 리포트**:
1. `test-report.html` - pytest HTML 리포트
2. `coverage-report/` - 커버리지 상세 분석
3. `test-logs.txt` - 테스트 로그 (실패 원인 분석)
4. `test-metrics.json` - 실행 시간, 통과율 메트릭

---

## 부록 A: pytest 설정 파일 (pytest.ini)

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
asyncio_mode = auto
markers =
    unit: Unit tests
    integration: Integration tests
    e2e: End-to-end tests
    slow: Slow running tests
```

---

## 부록 B: 테스트 파일 구조

```
vnd-chechk/
├── tests/
│   ├── conftest.py                    # Pytest 공통 픽스처
│   ├── unit/
│   │   ├── test_models.py            # ORM 모델 테스트
│   │   ├── test_database.py          # DB 레이어 테스트
│   │   └── test_utils.py             # 유틸리티 함수 테스트
│   ├── integration/
│   │   ├── test_db_migration.py      # DB 마이그레이션 테스트
│   │   ├── test_docker_compose.py    # Docker Compose 테스트
│   │   └── test_service_health.py    # 서비스 헬스체크 테스트
│   ├── e2e/
│   │   ├── test_user_flow.py         # 사용자 등록/로그인 플로우
│   │   ├── test_api_key_flow.py      # API Key 관리 플로우
│   │   └── test_audit_log_flow.py    # 감사 로그 기록 플로우
│   └── fixtures/
│       ├── db_fixtures.py            # DB 픽스처 (테스트 데이터)
│       └── http_fixtures.py          # HTTP 클라이언트 픽스처
├── requirements-dev.txt               # 테스트 의존성
└── TEST_PLAN.md                      # 본 문서
```

---

**최종 승인**: TBD  
**최종 수정**: 2026-04-20
