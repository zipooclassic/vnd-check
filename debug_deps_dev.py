"""BOM 그래프에서 패키지 이름 조회 확인"""
import asyncio, httpx, json, logging
logging.basicConfig(level=logging.DEBUG, format="%(name)s - %(message)s")

async def check_bom():
    url = "https://api.deps.dev/v3/systems/MAVEN/packages/org.springframework.boot%3Aspring-boot-dependencies/versions/1.5.9.RELEASE:dependencies"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(url)
        print(f"Status: {resp.status_code}")
        d = resp.json()
        nodes = d.get("nodes", [])
        print(f"총 노드 수: {len(nodes)}")
        
        # spring-boot-starter-web 찾기
        target = "org.springframework.boot:spring-boot-starter-web"
        matches = [n for n in nodes if n.get("versionKey", {}).get("name", "").lower() == target]
        print(f"\nspring-boot-starter-web 검색 결과: {len(matches)}개")
        for m in matches:
            print(f"  {json.dumps(m.get('versionKey'))}")
        
        # spring-boot-starter로 시작하는 것 모두 출력
        starters = [n for n in nodes if "spring-boot-starter" in n.get("versionKey", {}).get("name", "")]
        print(f"\nspring-boot-starter-* 전체 ({len(starters)}개):")
        for s in starters:
            vk = s.get("versionKey", {})
            print(f"  {vk.get('name')}@{vk.get('version')}")

asyncio.run(check_bom())
