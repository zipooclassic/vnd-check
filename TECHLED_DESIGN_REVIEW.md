# 기술 리드 설계 검토

**검토자**: TechLead (Claude Opus 4.6)
**검토일**: 2026-04-20
**대상 문서**: DEV_SPEC.md v1.0 (Architect)
**팀**: vnd-check-team

---

## 전체 평가

**조건부 승인 (Conditional Approval)**

설계의 골격(MSA 5개 서비스, 데이터 모델, Atomic Unit 분해)은 견고하고 구현 가능한 수준이며, 보안/비기능 요구사항도 합리적으로 정의되어 있다. 단, **인증/세션 모델, 트랜잭션 일관성, SPOF 영역**에 대해 구현 착수 전 보완이 필요하다.

---

## 주요 발견사항

### 심각 (Critical)

| 검토_ID | 심각도 | 영역 | 이슈 | 권고사항 |
|---------|--------|------|------|----------|
| REV-C01 | 심각 | 보안/인증 | `python-jose 3.3.0`은 2024년 이후 유지보수가 사실상 중단되었고 다수의 알려진 CVE(JWT bomb, algorithm confusion 가능성)가 존재. JWT 발급/검증의 핵심 라이브러리 | `PyJWT >= 2.9.0` 또는 `authlib`로 교체 권고. 알고리즘은 RS256 또는 HS256 명시 고정, `algorithms=[...]` 화이트리스트 강제 |
| REV-C02 | 심각 | 데이터 일관성 | 스냅샷 생성(Service A) 시 `libraries` upsert + `project_libraries` 매핑 + `snapshot.status` 갱신이 단일 트랜잭션으로 묶이는지 명세 없음. 중간 실패 시 좀비 데이터 발생 | 스냅샷 단위 트랜잭션 경계 명시. 외부 API(deps.dev) 호출은 트랜잭션 외부에서 수행 후, 결과만 트랜잭션 내에서 커밋 |
| REV-C03 | 심각 | SPOF | "Shared SQLite DB"가 5개 서비스에서 동시 접근. SQLite는 다중 프로세스 쓰기 시 lock contention 및 corruption 위험. Service B의 NVD 동기화(쓰기 폭증) 중 다른 서비스 영향 큼 | 개발 환경에서도 PostgreSQL 사용을 기본으로 권고하거나, SQLite 사용 시 WAL 모드 + 단일 writer 패턴 명시. 프로덕션 PostgreSQL 전환 시점/방법 명확화 |

### 높음 (High)

| 검토_ID | 심각도 | 영역 | 이슈 | 권고사항 |
|---------|--------|------|------|----------|
| REV-H01 | 높음 | 보안 | `access_token`(GitHub/GitLab PAT)을 fernet으로 암호화한다고 했으나, 키 로테이션 정책 및 키 저장 위치(KMS/Vault/.env) 미정의 | KEK/DEK 분리 또는 최소한 fernet key의 외부 시크릿 매니저 보관 명시. 로테이션 절차 추가 |
| REV-H02 | 높음 | 아키텍처 | Service C → Service D 호출이 동기 HTTP인데, LLM 응답 시간(<10s)이 분석 작업의 critical path를 막음. 라이브러리 100개 분석 시 LLM 호출 100회면 100초+ 소요 | LLM 호출은 비동기 큐(향후 Celery)로 분리하거나, 분석 완료 → LLM 조치법 별도 후처리 워크플로로 분리 |
| REV-H03 | 높음 | 기술 선택 | `claude-haiku-4-5` (Service D, line 558)와 `claude-opus-4-6`(line 303)이 혼재. anthropic SDK 0.42.0은 2025년 초 버전이며 최신 모델 ID 호환 확인 필요 | LLM 모델 ID 단일 소스화(설정 파일). anthropic SDK 최신 안정버전(>=0.50.x 가정) 검증 후 버전 고정 |
| REV-H04 | 높음 | API/RBAC | `AP` 역할은 "자기 프로젝트만"이라고 했으나, project ↔ user 소유 관계 테이블이 ERD에 없음 | `project_owners` 또는 `project_members(project_id, user_id, role)` 테이블 추가 |
| REV-H05 | 높음 | 외부 의존성 | OSV.dev, deps.dev, GitHub API의 rate limit/장애 대응 retry/backoff 정책이 "UpstreamError로 변환" 외에 구체화되지 않음 | tenacity 또는 자체 재시도 정책(exponential backoff, jitter, circuit breaker) 명시. 호출별 timeout 값 표 추가 |

### 보통 (Medium)

| 검토_ID | 심각도 | 영역 | 이슈 | 권고사항 |
|---------|--------|------|------|----------|
| REV-M01 | 보통 | DIP | 서비스 간 통신이 `service_X_client.py` 클래스로 추상화되어 있으나, 인터페이스(Protocol)가 없어 테스트 시 대체가 어려움 | `typing.Protocol` 또는 ABC로 인터페이스 분리, FastAPI Depends로 주입 |
| REV-M02 | 보통 | 데이터 모델 | `library_dependencies`의 `parent_id/child_id`가 같은 테이블 자기 참조이지만 사이클(순환 의존) 방지 제약/검증 로직 부재 | 삽입 시 사이클 감지(DFS) 또는 depth 상한(예: 10) 강제 |
| REV-M03 | 보통 | 마이그레이션 | Alembic 초기 마이그레이션(AU-06)만 정의. 향후 스키마 변경 시 down-grade/롤백 전략 부재 | 마이그레이션 작성 가이드(downgrade 필수, 데이터 마이그레이션 분리)를 CODING_STANDARDS에 추가 |
| REV-M04 | 보통 | 테스트 커버리지 | "단위 테스트 80%"만 정의. 통합/E2E 테스트 커버리지 목표 부재 | 통합 테스트 핵심 시나리오 목록(최소 10개) 명시 |
| REV-M05 | 보통 | 관측성 | `request_id` 전파 규칙이 Service E ↔ A/B/C/D 호출 사이에 명시되지 않음 | 모든 내부 호출에 `X-Request-Id` 헤더 전파 의무화 |

### 낮음 (Low)

| 검토_ID | 심각도 | 영역 | 이슈 | 권고사항 |
|---------|--------|------|------|----------|
| REV-L01 | 낮음 | 문서 | API 버전이 `/api/v1/...` 미적용 → 단일 버전 채택 사유 명시 | 1줄 보충 |
| REV-L02 | 낮음 | UI | AdminLTE 3.x는 jQuery 의존. 신규 개발이라면 부담 → 의도된 선택인지 확인 | 의사결정 메모 또는 대안(Bootstrap 5 + HTMX) 비교 |
| REV-L03 | 낮음 | 호환성 | Python 3.13 호환은 [미검증] 표기 적절. 단, 3.12 LTS 정책 확인 필요 | 부록에 Python 지원 정책 1줄 |

---

## 종합 의견 (한글, 200자 이상)

본 DEV_SPEC.md는 36개 Atomic Unit으로 구현 단위가 명확히 분해되어 있고, 5단계 Phase 구성이 점진적 통합에 적합하다. 데이터 모델 또한 PURL/CPE 양 축의 매칭 전략을 반영하여 합리적이며, RBAC/감사 로그/OWASP 대응 항목까지 포함해 보안 기준선도 충족한다. 다만 **(1) `python-jose` 의존성은 즉시 교체가 필요**하며, **(2) Service C → Service D 동기 LLM 호출 구조는 분석 SLA(60초)를 초과할 위험이 높아 비동기/후처리 분리가 권장된다.** 또한 SQLite를 5개 서비스가 공유하는 구조는 개발 단계에서도 lock contention을 유발하므로, PostgreSQL을 개발 환경 기본값으로 격상하는 안을 검토해야 한다. 위 심각/높음 5건이 보완되면 GATE-1 통과 및 구현 착수 가능하다고 판단한다.

---

## 승인 시점

- **현재 상태**: 조건부 승인 (Conditional Approval)
- **선결 조건**: REV-C01, REV-C02, REV-C03, REV-H02, REV-H04 (총 5건) 보완
- **보완 완료 시**: [GATE-1] 사용자 APPROVE 준비 완료
- **재검토 소요**: 보완안 수신 후 5분 내 최종 판단 가능

---

**검토 종료**
**TechLead**: Claude (Opus 4.6)
**최종 업데이트**: 2026-04-20
