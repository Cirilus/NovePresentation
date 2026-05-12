from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx
from loguru import logger


class AgnoLLMProviderError(RuntimeError):
    pass


class AgnoLLMProvider(ABC):
    provider_name: str

    @abstractmethod
    def validate_configuration(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def create_model(self, model_id: str) -> Any:
        raise NotImplementedError


class OpenAIResponsesProvider(AgnoLLMProvider):
    provider_name = "openai"

    def __init__(self, *, api_key: str | None, http_client: httpx.Client) -> None:
        self._api_key = api_key.strip() if api_key else None
        self._http_client = http_client

    def validate_configuration(self) -> None:
        if not self._api_key:
            raise AgnoLLMProviderError(
                "Для llm.provider=openai требуется llm.openai.api_key в config.yaml или LLM__OPENAI__API_KEY"
            )

    def create_model(self, model_id: str) -> Any:
        try:
            from agno.models.openai import OpenAIResponses
        except Exception as exc:  # pragma: no cover - depends on optional package state
            raise AgnoLLMProviderError(
                "Не удалось импортировать agno.models.openai.OpenAIResponses"
            ) from exc
        return OpenAIResponses(
            id=model_id,
            api_key=self._api_key,
            http_client=self._http_client,
        )


class OpenRouterProvider(AgnoLLMProvider):
    provider_name = "openrouter"

    def __init__(
        self,
        *,
        http_client: httpx.Client,
        api_key: str | None,
        app_url: str,
        app_title: str,
        use_responses_api: bool = False,
        use_free_model: bool = False,
    ) -> None:
        self._http_client = http_client
        self._api_key = api_key.strip() if api_key else None
        self._app_url = app_url.strip() or "http://localhost"
        self._app_title = app_title.strip() or "novapresentation-backend"
        self._use_responses_api = use_responses_api
        self._use_free_model = use_free_model

    def validate_configuration(self) -> None:
        if not self._api_key:
            raise AgnoLLMProviderError(
                "Для llm.provider=openrouter требуется llm.openrouter.api_key в config.yaml или LLM__OPENROUTER__API_KEY"
            )

        try:
            import openai  # noqa: F401
        except Exception as exc:  # pragma: no cover - runtime env specific
            raise AgnoLLMProviderError(
                "Для llm.provider=openrouter требуется пакет 'openai'. "
                "Обновите зависимости backend (например, `uv sync`)."
            ) from exc

    def _choose_free_model(
        self,
        *,
        min_context: int = 32000,
    ) -> str:
        if not self._api_key:
            raise AgnoLLMProviderError(
                "Для выбора бесплатной модели OpenRouter требуется llm.openrouter.api_key в config.yaml или LLM__OPENROUTER__API_KEY"
            )

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "HTTP-Referer": self._app_url,
            "X-Title": self._app_title,
        }

        try:
            response = self._http_client.get(
                "https://openrouter.ai/api/v1/models",
                headers=headers,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AgnoLLMProviderError(
                "Не удалось получить список моделей OpenRouter для выбора бесплатной модели"
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise AgnoLLMProviderError(
                "OpenRouter вернул некорректный JSON при выборе бесплатной модели"
            ) from exc
        if not isinstance(payload, dict):
            raise AgnoLLMProviderError(
                "OpenRouter вернул неожиданный формат ответа при выборе бесплатной модели"
            )
        data = payload.get("data") or []

        def _is_zero(value: object) -> bool:
            if value is None:
                return True
            try:
                return float(str(value)) == 0.0
            except Exception:
                return False

        best_model_id: str | None = None
        best_context = 0

        for item in data:
            if not isinstance(item, dict):
                continue

            mid = str(item.get("id") or "")

            pricing = item.get("pricing") or {}
            if not isinstance(pricing, dict):
                pricing = {}

            prompt_price = pricing.get("prompt")
            completion_price = pricing.get("completion")

            is_free = (
                mid.endswith(":free")
                or _is_zero(prompt_price)
                or _is_zero(completion_price)
            )
            if not is_free:
                continue

            top_provider = item.get("top_provider") or {}
            context_length = 0
            if isinstance(top_provider, dict):
                context_length = int(top_provider.get("context_length") or 0)

            if context_length <= 0:
                context_length = int(item.get("context_length") or 0)

            if context_length < min_context:
                continue

            if context_length > best_context:
                best_context = context_length
                best_model_id = mid

        if not best_model_id:
            raise AgnoLLMProviderError(
                "Не удалось подобрать бесплатную модель OpenRouter с достаточным контекстом"
            )

        logger.info(
            "OpenRouter selected free model: id='{}', context_length={}",
            best_model_id,
            best_context,
        )
        return best_model_id

    def create_model(self, model_id: str) -> Any:
        self.validate_configuration()
        effective_model_id = model_id
        if self._use_free_model:
            effective_model_id = self._choose_free_model()

        try:
            if self._use_responses_api:
                from agno.models.openrouter import OpenRouterResponses

                return OpenRouterResponses(
                    id=effective_model_id,
                    api_key=self._api_key,
                )

            from agno.models.openrouter import OpenRouter

            return OpenRouter(
                id=effective_model_id,
                api_key=self._api_key,
                name=self._app_title,
                http_client=self._http_client,
            )
        except Exception as exc:  # pragma: no cover - depends on optional package state
            mode = "OpenRouterResponses" if self._use_responses_api else "OpenRouter"
            raise AgnoLLMProviderError(
                f"Не удалось импортировать agno.models.openrouter.{mode}: {exc}"
            ) from exc


class GroqProvider(AgnoLLMProvider):
    provider_name = "groq"

    def __init__(self, *, api_key: str | None, http_client: httpx.Client) -> None:
        self._api_key = api_key.strip() if api_key else None
        self._http_client = http_client

    def validate_configuration(self) -> None:
        if not self._api_key:
            raise AgnoLLMProviderError(
                "Для llm.provider=groq требуется llm.groq.api_key в config.yaml или LLM__GROQ__API_KEY"
            )

        try:
            import groq  # noqa: F401
        except Exception as exc:  # pragma: no cover - runtime env specific
            raise AgnoLLMProviderError(
                "Для llm.provider=groq требуется пакет 'groq'. "
                "Обновите зависимости backend"
            ) from exc

    def create_model(self, model_id: str) -> Any:
        self.validate_configuration()
        effective_model_id = model_id.strip()
        if not effective_model_id:
            raise AgnoLLMProviderError(
                "Для llm.provider=groq требуется llm.model_id в config.yaml или LLM__MODEL_ID"
            )

        logger.info("Groq configured model: id='{}'", effective_model_id)

        try:
            from agno.models.groq import Groq

            return Groq(
                id=effective_model_id,
                api_key=self._api_key,
                http_client=self._http_client,
            )
        except Exception as exc:  # pragma: no cover - depends on optional package state
            raise AgnoLLMProviderError(
                f"Не удалось импортировать agno.models.groq.Groq: {exc}"
            ) from exc


class GoogleAIStudioProvider(AgnoLLMProvider):
    provider_name = "google"

    def __init__(self, *, api_key: str | None) -> None:
        self._api_key = api_key.strip() if api_key else None

    def validate_configuration(self) -> None:
        if not self._api_key:
            raise AgnoLLMProviderError(
                "Для llm.provider=google требуется llm.google.api_key в config.yaml или LLM__GOOGLE__API_KEY"
            )

        try:
            from google import genai  # noqa: F401
        except Exception as exc:  # pragma: no cover - runtime env specific
            raise AgnoLLMProviderError(
                "Для llm.provider=google требуется пакет 'google-genai'. "
                "Обновите зависимости backend"
            ) from exc

    def create_model(self, model_id: str) -> Any:
        self.validate_configuration()
        effective_model_id = model_id.strip()
        if not effective_model_id:
            raise AgnoLLMProviderError(
                "Для llm.provider=google требуется llm.model_id в config.yaml или LLM__MODEL_ID"
            )

        logger.info("Google AI Studio configured model: id='{}'", effective_model_id)

        try:
            from agno.models.google import Gemini

            return Gemini(
                id=effective_model_id,
                api_key=self._api_key,
            )
        except Exception as exc:  # pragma: no cover - depends on optional package state
            raise AgnoLLMProviderError(
                f"Не удалось импортировать agno.models.google.Gemini: {exc}"
            ) from exc


def build_agno_llm_provider(
    provider_name: str,
    *,
    openai_api_key: str | None,
    openrouter_use_responses_api: bool,
    openrouter_use_free_model: bool,
    openrouter_api_key: str | None,
    openrouter_app_url: str,
    openrouter_app_title: str,
    groq_api_key: str | None,
    google_api_key: str | None,
    http_client: httpx.Client,
) -> AgnoLLMProvider:
    normalized = provider_name.strip().lower()
    if normalized == OpenAIResponsesProvider.provider_name:
        return OpenAIResponsesProvider(
            api_key=openai_api_key,
            http_client=http_client,
        )

    if normalized == OpenRouterProvider.provider_name:
        return OpenRouterProvider(
            http_client=http_client,
            api_key=openrouter_api_key,
            app_url=openrouter_app_url,
            app_title=openrouter_app_title,
            use_responses_api=openrouter_use_responses_api,
            use_free_model=openrouter_use_free_model,
        )

    if normalized == GroqProvider.provider_name:
        return GroqProvider(
            api_key=groq_api_key,
            http_client=http_client,
        )

    if normalized == GoogleAIStudioProvider.provider_name:
        return GoogleAIStudioProvider(
            api_key=google_api_key,
        )

    raise AgnoLLMProviderError(
        f"Неподдерживаемый llm.provider: {provider_name}. Ожидается 'openai', 'openrouter', 'groq' или 'google'"
    )
