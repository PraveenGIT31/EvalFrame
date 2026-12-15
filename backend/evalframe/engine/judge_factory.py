"""Factory for DeepEval Judge LLM instances across multiple providers."""

from __future__ import annotations

import os
from typing import Any, Optional

from deepeval.models.base_model import DeepEvalBaseLLM

from evalframe.config import Settings
from evalframe.models.schemas import JudgeConfig, JudgeProvider


class OpenAICompatibleJudge(DeepEvalBaseLLM):
    """DeepEvalBaseLLM wrapper for arbitrary OpenAI-compatible HTTP endpoints."""

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: Optional[str] = None,
        temperature: float = 0.0,
    ) -> None:
        self.model_name = model
        self.base_url = base_url
        self.api_key = api_key or "not-required"
        self.temperature = temperature
        self._client: Any = None
        super().__init__(model)

    def load_model(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(base_url=self.base_url, api_key=self.api_key)
        return self._client

    def generate(self, prompt: str, schema: Any = None) -> Any:
        client = self.load_model()
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        if schema is not None:
            resp = client.beta.chat.completions.parse(**kwargs, response_format=schema)
            return resp.choices[0].message.parsed
        resp = client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""

    async def a_generate(self, prompt: str, schema: Any = None) -> Any:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(base_url=self.base_url, api_key=self.api_key)
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        if schema is not None:
            resp = await client.beta.chat.completions.parse(**kwargs, response_format=schema)
            return resp.choices[0].message.parsed
        resp = await client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""

    def get_model_name(self) -> str:
        return self.model_name


def _sync_provider_env(settings: Settings) -> None:
    """Propagate Settings credentials into process env so DeepEval models find them."""
    env_pairs = {
        "OPENAI_API_KEY": settings.openai_api_key,
        "ANTHROPIC_API_KEY": settings.anthropic_api_key,
        "GOOGLE_API_KEY": settings.resolved_google_key,
        "GEMINI_API_KEY": settings.resolved_google_key,
        "AZURE_OPENAI_API_KEY": settings.azure_openai_api_key,
        "AZURE_OPENAI_ENDPOINT": settings.azure_openai_endpoint,
        "OPENAI_API_VERSION": settings.openai_api_version,
    }
    for key, value in env_pairs.items():
        if value and not os.environ.get(key):
            os.environ[key] = value


def build_judge_model(config: JudgeConfig, settings: Settings) -> Any:
    """Build a DeepEval-compatible judge model for metrics and Synthesizer."""
    _sync_provider_env(settings)

    if config.provider == JudgeProvider.OPENAI:
        from deepeval.models import GPTModel

        return GPTModel(model=config.model, temperature=config.temperature)

    if config.provider == JudgeProvider.ANTHROPIC:
        from deepeval.models import AnthropicModel

        return AnthropicModel(model=config.model, temperature=config.temperature)

    if config.provider == JudgeProvider.GEMINI:
        from deepeval.models import GeminiModel

        return GeminiModel(
            model_name=config.model,
            api_key=settings.resolved_google_key,
            temperature=config.temperature,
        )

    if config.provider == JudgeProvider.AZURE_OPENAI:
        from deepeval.models import AzureOpenAIModel

        return AzureOpenAIModel(
            model_name=config.model,
            deployment_name=config.deployment_name or config.model,
            azure_openai_api_key=settings.azure_openai_api_key,
            openai_api_version=settings.openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint,
            temperature=config.temperature,
        )

    if config.provider == JudgeProvider.OLLAMA:
        from deepeval.models import OllamaModel

        return OllamaModel(
            model=config.model,
            base_url=config.base_url or settings.ollama_base_url,
            temperature=config.temperature,
        )

    if config.provider == JudgeProvider.OPENAI_COMPATIBLE:
        if not config.base_url:
            raise ValueError("JudgeProvider.OPENAI_COMPATIBLE requires 'base_url'.")
        return OpenAICompatibleJudge(
            model=config.model,
            base_url=config.base_url,
            api_key=settings.openai_api_key,
            temperature=config.temperature,
        )

    raise ValueError(f"Unsupported judge provider: {config.provider}")
