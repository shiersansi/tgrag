from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from openai import AsyncOpenAI


class LLMClient(Protocol):
    async def complete(self, prompt: str) -> str:
        ...


@dataclass
class OpenAICompatibleLLMClient:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.0

    def __post_init__(self) -> None:
        self._client = AsyncOpenAI(base_url=self.base_url, api_key=self.api_key)

    async def complete(self, prompt: str) -> str:
        response = await self._client.chat.completions.create(
            model=self.model,
            temperature=self.temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""

