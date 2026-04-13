"""
Service D - LLM 서비스
OpenAI/Anthropic LLM을 통한 취약점 조치법 생성
"""
from datetime import datetime
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from app.config import settings
from common.models import VulnerabilityResult, VulnerabilityLLMAdvice, CVEEntry, Library
from common.utils.logger import get_logger

logger = get_logger("vnd-llm-agent.service")

REMEDIATION_PROMPT_TEMPLATE = """당신은 소프트웨어 보안 전문가입니다. 다음 취약점에 대한 조치 방법을 한국어로 상세히 설명해주세요.

## 취약점 정보
- **CVE ID**: {cve_id}
- **취약한 라이브러리**: {library_name} {library_version} ({ecosystem})
- **CVSS 점수**: {cvss_score}
- **심각도**: {severity}
- **취약점 설명**: {description}

## 요청 사항
다음 항목을 포함하여 마크다운 형식으로 조치 방법을 작성해주세요:

1. **취약점 요약**: 이 취약점이 무엇인지 간략히 설명
2. **영향 범위**: 어떤 상황에서 취약점이 발생하는지
3. **즉시 조치 방법**: 
   - 라이브러리 업그레이드 방법 (권장 버전 포함)
   - 임시 완화 방법 (업그레이드 불가 시)
4. **코드 예시**: 수정 전/후 코드 예시 (해당되는 경우)
5. **추가 참고사항**: 관련 보안 권고사항 또는 주의사항

간결하고 실용적인 조치 방법을 제공해주세요."""


class LLMService:
    """LLM 서비스 - OpenAI/Anthropic 지원"""

    def __init__(self, db: Session):
        self.db = db

    async def generate_advice(
        self,
        vulnerability_id: int,
        cve_id: str,
        library_name: str,
        library_version: str,
        ecosystem: str = "",
    ) -> Optional[VulnerabilityLLMAdvice]:
        """취약점 조치법 생성 (캐시 확인 후 LLM 호출)"""

        # 이미 생성된 조치법 확인
        existing = (
            self.db.query(VulnerabilityLLMAdvice)
            .filter(VulnerabilityLLMAdvice.vulnerability_id == vulnerability_id)
            .first()
        )
        if existing:
            return existing

        # CVE 정보 조회
        cve = self.db.query(CVEEntry).filter(CVEEntry.cve_id == cve_id).first()
        if not cve:
            logger.warning(f"CVE를 찾을 수 없음: {cve_id}")
            return None

        # 프롬프트 생성
        prompt = REMEDIATION_PROMPT_TEMPLATE.format(
            cve_id=cve_id,
            library_name=library_name,
            library_version=library_version,
            ecosystem=ecosystem,
            cvss_score=cve.cvss_v3_score or "N/A",
            severity=cve.severity.value if cve.severity else "N/A",
            description=(cve.description or "")[:1000],
        )

        # LLM 호출
        provider = settings.default_llm_provider
        try:
            content, model, prompt_tokens, completion_tokens = await self._call_llm(prompt, provider)
        except Exception as e:
            logger.error(f"LLM 호출 실패 ({provider}): {e}")
            # 다른 provider로 폴백
            alt_provider = "anthropic" if provider == "openai" else "openai"
            try:
                content, model, prompt_tokens, completion_tokens = await self._call_llm(prompt, alt_provider)
                provider = alt_provider
            except Exception as e2:
                logger.error(f"LLM 폴백 실패 ({alt_provider}): {e2}")
                return None

        # DB 저장
        advice = VulnerabilityLLMAdvice(
            vulnerability_id=vulnerability_id,
            llm_provider=provider,
            llm_model=model,
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        self.db.add(advice)
        self.db.commit()
        self.db.refresh(advice)

        logger.info(f"LLM 조치법 생성 완료: vuln_id={vulnerability_id}, cve={cve_id}, provider={provider}")
        return advice

    async def _call_llm(self, prompt: str, provider: str) -> Tuple[str, str, int, int]:
        """LLM API 호출"""
        if provider == "openai":
            return await self._call_openai(prompt)
        elif provider == "anthropic":
            return await self._call_anthropic(prompt)
        else:
            raise ValueError(f"지원하지 않는 LLM 제공자: {provider}")

    async def _call_openai(self, prompt: str) -> Tuple[str, str, int, int]:
        """OpenAI API 호출"""
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY가 설정되지 않았습니다.")

        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        response = await client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "당신은 소프트웨어 보안 전문가입니다."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=2000,
            temperature=0.3,
        )
        content = response.choices[0].message.content or ""
        return (
            content,
            settings.openai_model,
            response.usage.prompt_tokens if response.usage else 0,
            response.usage.completion_tokens if response.usage else 0,
        )

    async def _call_anthropic(self, prompt: str) -> Tuple[str, str, int, int]:
        """Anthropic API 호출"""
        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY가 설정되지 않았습니다.")

        import anthropic
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await client.messages.create(
            model=settings.anthropic_model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        content = response.content[0].text if response.content else ""
        return (
            content,
            settings.anthropic_model,
            response.usage.input_tokens if response.usage else 0,
            response.usage.output_tokens if response.usage else 0,
        )
