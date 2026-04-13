# 전이 의존성 계층 분석 기능 개발 방향

> 작성일: 2026-02-19  
> 최종 수정: 2026-02-19 (전체 생태계 확장 + ecosystem 명칭 정확도 개선)  
> 관련 요구사항: REQ-A-002, REQ-A-003

---

## 1. 현재 문제점 분석

### 1.1 Gradle 파싱 오류
```
org.springframework.boot:spring-boot-gradle-plugin   ${springBootVersion}  ← 변수 미치환
'org.springframework.boot:spring-boot-starter-web')  ← 라이브러리명에 따옴표/괄호 포함
'org.springframework.boot:spring-boot-starter-actuator   unknown           ← 버전 미해소
```

**원인**:
- `buildscript { ext { springBootVersion = '1.5.9.RELEASE' } }` 변수 추출 미구현
- 정규식이 `compile('group:artifact')` 파싱 시 따옴표/괄호를 잘못 캡처
- BOM 관리 버전(버전 없는 의존성)에 `unknown` 저장 후 화면에 그대로 노출

### 1.2 ecosystem 명칭 오류 ← **신규 발견**

현재 `java_parser.py`가 pom.xml과 build.gradle 모두에 `ecosystem="maven"` 저장:

| 실제 파일 | 현재 ecosystem 값 | 올바른 값 |
|----------|-----------------|---------|
| `pom.xml` (Maven) | `maven` | ✅ `maven` |
| `build.gradle` (Gradle) | `maven` | ❌ → `gradle` |
| `build.gradle.kts` (Kotlin DSL) | `maven` | ❌ → `gradle` |

Gradle은 Maven Central 저장소를 사용하더라도 **빌드 도구 생태계는 `gradle`이 맞음**.  
이는 CVE 매핑 정확도, PURL 생성, deps.dev API 호출 정확도에 모두 영향을 미침.

### 1.3 전이 의존성 미수집
현재는 **선언 파일(pom.xml, build.gradle 등)만 파싱** → 직접 선언 의존성만 수집됨.  
전이 의존성(indirect/transitive)은 전혀 수집하지 않음.

---

## 2. ecosystem 명칭 표준화 설계

### 2.1 전체 파서별 ecosystem 값 정의

REQ-A-002의 모든 지원 형식에 대해 ecosystem 값을 표준 정의:

| 파서 파일 | 파싱 대상 | 현재 ecosystem | 수정 후 |
|---------|---------|-------------|--------|
| `java_parser.py` | pom.xml | `maven` | ✅ `maven` |
| `java_parser.py` | build.gradle, build.gradle.kts | `maven` | ❌ → `gradle` |
| `nodejs_parser.py` | package.json, package-lock.json, yarn.lock | `npm` | ✅ `npm` |
| `python_parser.py` | requirements.txt, pyproject.toml, Pipfile, setup.py | `pypi` | ✅ `pypi` |
| `go_ruby_parser.py` | go.mod, go.sum | `go` | ✅ `go` |
| `go_ruby_parser.py` | Gemfile, Gemfile.lock | `gem` | ✅ `gem` |
| `dotnet_parser.py` | *.csproj, *.fsproj, Directory.Packages.props | `nuget` | ✅ `nuget` |

**수정 대상**: `java_parser.py`의 `_parse_gradle()` 메서드만 `ecosystem="gradle"`로 변경

### 2.2 PURL 생성 매핑 수정

`common/utils/hash.py`의 `generate_purl()` 함수도 `gradle` ecosystem 매핑 추가:

```python
ecosystem_map = {
    "pypi":   "pypi",
    "npm":    "npm",
    "maven":  "maven",
    "gradle": "maven",  # Gradle은 Maven Central 패키지지만 ecosystem 식별은 gradle
    "go":     "golang",
    "gem":    "gem",
    "nuget":  "nuget",
}
```

> **참고**: PURL spec 기준으로 Gradle 패키지의 PURL 타입은 `pkg:maven`이 맞으나,  
> 시스템 내부 ecosystem 식별자는 `gradle`로 분리 관리하여 빌드 도구 추적 가능

---

## 3. 전체 생태계 전이 의존성 수집 방향

### 3.1 생태계별 전이 의존성 해소 방법

REQ-A-002의 전체 지원 생태계에 대해 전이 의존성 수집 전략:

| 생태계 | ecosystem 값 | deps.dev system | 전이 의존성 해소 방법 | 비고 |
|--------|------------|-----------------|------------------|-----|
| **Maven** | `maven` | `MAVEN` | deps.dev API → POM 재귀 파싱 | ✅ 완전 지원 |
| **Gradle** | `gradle` | `MAVEN` | deps.dev API (Maven Central 기반) | ✅ 완전 지원 |
| **npm** | `npm` | `NPM` | deps.dev API | ✅ 완전 지원 |
| **PyPI** | `pypi` | `PYPI` | deps.dev API | ✅ 완전 지원 |
| **Go** | `go` | `GO` | deps.dev API | ✅ 완전 지원 |
| **RubyGems** | `gem` | `RUBYGEMS` | deps.dev API | ✅ 완전 지원 |
| **NuGet** | `nuget` | `NUGET` | deps.dev API | ✅ 완전 지원 |

> **deps.dev API**는 위 7개 생태계 모두 지원 → **단일 클라이언트**로 전 생태계 전이 의존성 처리 가능

### 3.2 deps.dev API 활용 방식

```
GET https://api.deps.dev/v3/systems/{system}/packages/{package}/versions/{version}/dependencies

예시:
- Maven:   GET .../MAVEN/packages/org.springframework.boot%3Aspring-boot-starter-web/versions/3.2.0/dependencies
- npm:     GET .../NPM/packages/%40react%2Fcore/versions/18.2.0/dependencies
- PyPI:    GET .../PYPI/packages/requests/versions/2.31.0/dependencies
- NuGet:   GET .../NUGET/packages/Microsoft.AspNetCore.App/versions/8.0.0/dependencies
- Go:      GET .../GO/packages/github.com%2Fjin-guo%2Fgin/versions/v1.9.1/dependencies
- RubyGems: GET .../RUBYGEMS/packages/rails/versions/7.1.0/dependencies
```

> **인증 불필요** (공개 API) / Rate limit: 100 req/s / 응답: 직접+전이 의존성 노드 트리

### 3.3 ecosystem → deps.dev system 매핑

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

---

## 4. 데이터 모델 변경

### 4.1 `library_dependencies` 테이블 추가 (신규)

```sql
-- Adjacency List 패턴으로 계층 관계 저장
CREATE TABLE library_dependencies (
    id              INTEGER PRIMARY KEY,
    snapshot_id     INTEGER NOT NULL REFERENCES project_snapshots(id) ON DELETE CASCADE,
    parent_lib_id   INTEGER REFERENCES libraries(id),  -- NULL = 루트(직접 의존성)
    child_lib_id    INTEGER NOT NULL REFERENCES libraries(id),
    depth           INTEGER NOT NULL DEFAULT 0,  -- 0=직접, 1=1단계 전이, ...
    dependency_type VARCHAR(50),                 -- "compile", "runtime", "test", "optional"
    scope           VARCHAR(50),                 -- "direct", "transitive"
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(snapshot_id, parent_lib_id, child_lib_id)
);
```

**Adjacency List 선택 이유**:
- 계층 탐색 단순 (`WHERE parent_lib_id = ?`)
- SQLite CTE 재귀 쿼리로 전체 트리 조회 가능
- 순환 참조 방지: `max_depth=10` 제한

### 4.2 수집 흐름

```
[분석 흐름]

1. 파일 파싱 (직접 의존성, 전체 생태계)
   └─ ecosystem 올바른 값으로 저장 (gradle/maven 구분)

2. 버전 확정 (변수 치환 + BOM 해소)
   └─ Gradle: ext{} 변수 추출 후 ${var} 치환
   └─ Maven: properties 태그 치환

3. 전이 의존성 재귀 수집 (deps.dev API)
   └─ 직접 의존성 목록 → 병렬 API 호출 (asyncio.gather)
   └─ 각 응답에서 children 재귀 탐색
   └─ max_depth=5 / in-memory seen_set으로 중복/순환 차단

4. DB 저장
   └─ libraries: 고유 라이브러리 (name+version+ecosystem)
   └─ project_libraries: 직접 의존성 (is_direct=True)
   └─ library_dependencies: 전체 계층 관계 (parent→child)
```

---

## 5. API 변경 설계

### 5.1 신규 엔드포인트: `/projects/{id}/libraries/tree`

```json
// 응답 예시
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
          "children": [
            {
              "name": "org.springframework:spring-core",
              "version": "6.1.15",
              "depth": 2,
              "children": []
            }
          ]
        }
      ]
    }
  ],
  "flat": [...]
}
```

### 5.2 역추적 API: `/libraries/{lib_id}/dependents`
취약점 발견 시 "이 라이브러리를 사용하는 직접 의존성은?"을 조회하는 역방향 API

---

## 6. 프론트엔드 변경 - 결과 팝업 Hierarchy View

결과 팝업에 두 가지 탭 제공:

| 탭 | 내용 |
|----|------|
| **📋 목록 (Flat)** | 전체 라이브러리 테이블 (현재 방식 유지, 엑셀 다운로드) |
| **🌳 계층 (Hierarchy)** | 직접 의존성 루트 기준 트리 (접기/펼치기) |

**Hierarchy View 기능**:
- 각 노드에 ecosystem 배지 표시 (`gradle`, `maven`, `nuget` 등)
- CVE 취약점 연동 시 취약 노드 빨간색 하이라이트
- 취약 라이브러리 → 부모 경로 역추적 하이라이트 표시

---

## 7. 구현 단계별 계획

> **전체 구현 상태**: 최종 검토일 2026-02-19 — Phase 1·2·3 **모두 완료** ✅

### Phase 1: 파싱 정확도 수정 ✅ 완료
- [x] `java_parser.py`: `ext {}` 변수 추출 + `${var}` 치환  
  → `_extract_gradle_variables()` + `_resolve_gradle_version()` 구현
- [x] `java_parser.py`: Gradle `_parse_gradle()` → `ecosystem="gradle"` 변경  
  → `ecosystem="gradle"` 직접 지정으로 저장
- [x] `java_parser.py`: 정규식 수정 (따옴표/괄호 trim 오류 수정)  
  → `pattern_with_ver`, `pattern_no_ver` 정규식으로 따옴표/괄호 올바르게 캡처
- [x] `common/utils/hash.py`: `generate_purl()`에 `gradle` 매핑 추가  
  → `"gradle": "maven"` 매핑 추가 완료

### Phase 2: 전이 의존성 수집 (DB + 백엔드) ✅ 완료
- [x] `common/models/library.py`: `LibraryDependency` 모델 추가  
  → Adjacency List 방식, `snapshot_id/parent_lib_id/child_lib_id/depth` 컬럼 구현
- [x] `service-a-collector/app/services/deps_dev_client.py`: **신규** deps.dev API 클라이언트  
  - 전체 생태계 지원 (MAVEN/NPM/PYPI/GO/RUBYGEMS/NUGET)
  - 비동기 병렬 처리 (`asyncio.gather`) + in-memory 캐시 + `MAX_DEPTH=5` 제한
  - BOM 버전 자동 해소 (`_resolve_bom_version()`)
- [x] `service-a-collector/app/services/collector_service.py`: 전이 의존성 수집 orchestration  
  → `_save_dependency_trees()` + Spring Boot BOM 자동 감지 구현
- [x] `service-a-collector/app/api/v1/projects.py`: `/libraries/tree` 엔드포인트  
  → `GET /{project_id}/libraries/tree` 라우트, 트리+flat 응답 구현

### Phase 3: 프론트엔드 ✅ 완료
- [x] `service-e-admin/backend/app/api/v1/projects.py`: tree API 프록시 추가  
  → `GET /{project_id}/libraries/tree` 프록시 라우트 구현
- [x] `service-e-admin/frontend/src/api/client.ts`: `libraryTree()` 클라이언트 함수 추가
- [x] `service-e-admin/frontend/src/components/LibraryResultModal.tsx`: Hierarchy View 탭 추가  
  → `📋 목록 (flat)` / `🌳 계층 (tree)` 탭 전환, `TreeNodeView` 컴포넌트(접기/펼치기) 구현
  → ecosystem 배지 색상 컬러코딩, 자식 수 표시

### 향후 고려 사항 (미구현)
- [ ] `library_dependencies` 테이블 DB migration 실행 확인 (create_db_tables.py 재실행 필요)
- [ ] 취약점 연동 시 취약 노드 빨간색 하이라이트 (CVE 발견 라이브러리 표시)
- [ ] 역추적 API: `/libraries/{lib_id}/dependents` (취약 라이브러리 → 직접 의존성 경로 추적)

---

## 8. 수정 파일 범위 요약

| 파일 | 변경 유형 | Phase | 비고 |
|------|----------|-------|------|
| `service-a-collector/app/parsers/java_parser.py` | 수정 | 1 | ecosystem 분리, 변수 치환, 정규식 수정 |
| `common/utils/hash.py` | 수정 | 1 | gradle PURL 매핑 추가 |
| `common/models/library.py` | 수정 | 2 | LibraryDependency 모델 추가 |
| `service-a-collector/app/services/deps_dev_client.py` | **신규** | 2 | 전체 생태계 deps.dev API 클라이언트 |
| `service-a-collector/app/services/collector_service.py` | 수정 | 2 | 전이 의존성 수집 흐름 추가 |
| `service-a-collector/app/api/projects.py` | 수정 | 2 | /libraries/tree 엔드포인트 추가 |
| `service-e-admin/backend/app/main.py` | 수정 | 3 | tree API 프록시 |
| `service-e-admin/frontend/src/pages/ProjectsPage.jsx` | 수정 | 3 | Hierarchy View 탭 |

---

## 9. REQ-A-002, REQ-A-003 갱신 제안

```markdown
#### REQ-A-002 (개정): 의존성 파일 파싱 + 전이 의존성 수집
| 언어 | 파일 | ecosystem 값 | 전이 수집 |
|------|------|------------|---------|
| Python | requirements.txt, pyproject.toml, Pipfile, setup.py | pypi | ✅ deps.dev |
| Node.js | package.json, package-lock.json, yarn.lock | npm | ✅ deps.dev |
| Java (Maven) | pom.xml | maven | ✅ deps.dev |
| Java (Gradle) | build.gradle, build.gradle.kts | gradle | ✅ deps.dev (MAVEN 시스템) |
| Go | go.mod, go.sum | go | ✅ deps.dev |
| Ruby | Gemfile, Gemfile.lock | gem | ✅ deps.dev (RUBYGEMS 시스템) |
| .NET | *.csproj, Directory.Packages.props | nuget | ✅ deps.dev |

#### REQ-A-003 (개정): 라이브러리 정보 저장
- 직접 선언 의존성: 파싱 파일에서 추출 (ecosystem 정확한 값 저장)
- 전이 의존성: deps.dev API로 재귀 수집 (최대 5단계)
- 계층 구조: library_dependencies 테이블 (Adjacency List)
- flat / hierarchy 두 가지 API 응답 제공
- 취약점 역추적: CVE 발견 라이브러리 → 직접 의존성 경로 추적
```
