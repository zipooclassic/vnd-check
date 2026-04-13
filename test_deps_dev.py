"""BOM 컨텍스트 포함 통합 테스트"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "service-a-collector"))
sys.path.insert(0, os.path.dirname(__file__))

import asyncio
import logging
logging.basicConfig(level=logging.INFO, format="%(name)s - %(message)s")

from app.services.deps_dev_client import DepsDevClient

async def test():
    client = DepsDevClient()

    # springboot-webservice 시나리오
    direct_libs = [
        {"name": "org.springframework.boot:spring-boot-gradle-plugin", "version": "1.5.9.RELEASE", "ecosystem": "gradle"},
        {"name": "io.spring.gradle:dependency-management-plugin", "version": "1.0.4.RELEASE", "ecosystem": "gradle"},
        {"name": "pl.allegro.tech.boot:handlebars-spring-boot-starter", "version": "0.2.15", "ecosystem": "gradle"},
        {"name": "org.springframework.boot:spring-boot-starter-actuator", "version": "managed", "ecosystem": "gradle"},
        {"name": "org.springframework.boot:spring-boot-starter-data-jpa", "version": "managed", "ecosystem": "gradle"},
        {"name": "org.springframework.boot:spring-boot-starter-web", "version": "managed", "ecosystem": "gradle"},
        {"name": "org.mariadb.jdbc:mariadb-java-client", "version": "managed", "ecosystem": "gradle"},
        {"name": "com.h2database:h2", "version": "managed", "ecosystem": "gradle"},
        {"name": "org.projectlombok:lombok", "version": "managed", "ecosystem": "gradle"},
        {"name": "org.springframework.boot:spring-boot-starter-test", "version": "managed", "ecosystem": "gradle"},
    ]

    bom_context = {
        "name": "org.springframework.boot:spring-boot-dependencies",
        "version": "1.5.9.RELEASE",
        "system": "MAVEN",
    }

    print("=== BOM 컨텍스트 포함 전이 의존성 수집 ===")
    trees = await client.get_all_transitive(direct_libs, bom_context=bom_context)
    print(f"\n총 트리 수: {len(trees)}")

    total_children = 0
    for t in trees:
        child_count = len(t.children)
        total_children += child_count
        print(f"  [{t.name}@{t.version}] → 직접 자식 {child_count}개")
        for c in t.children[:3]:
            print(f"    └─ {c.name}@{c.version} ({len(c.children)}자식)")

    print(f"\n총 직접 자식 전이 의존성: {total_children}개")

asyncio.run(test())
