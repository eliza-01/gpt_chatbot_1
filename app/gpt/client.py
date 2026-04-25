import json
import logging
from typing import Any

from openai import AsyncOpenAI

from app.config import Settings
from app.gpt.schemas import ProfileAnalysisOut

logger = logging.getLogger(__name__)


class GPTClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key or "missing-key",
            base_url=settings.openai_base_url or None,
            timeout=settings.openai_timeout_seconds,
        )

    async def reply(self, messages: list[dict[str, str]], *, reason: str) -> str:
        logger.info("GPT call reason=%s model=%s", reason, self.settings.openai_model)
        response = await self.client.chat.completions.create(
            model=self.settings.openai_model,
            messages=messages,
            temperature=self.settings.openai_temperature,
            max_tokens=self.settings.openai_max_output_tokens,
        )
        return response.choices[0].message.content or ""

    async def analyze_profile(self, system_prompt: str, user_prompt: str, *, reason: str) -> ProfileAnalysisOut:
        logger.info("GPT profile call reason=%s model=%s", reason, self.settings.openai_profile_model)
        response = await self.client.chat.completions.create(
            model=self.settings.openai_profile_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.settings.openai_profile_temperature,
            max_tokens=self.settings.openai_profile_max_output_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        try:
            data: dict[str, Any] = json.loads(content)
        except json.JSONDecodeError:
            logger.warning("Profile analysis returned invalid JSON: %r", content[:300])
            data = {}
        return ProfileAnalysisOut.model_validate(data)
