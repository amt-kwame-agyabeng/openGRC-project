import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
import json
import logging
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.core.exceptions import (
    AIProviderConfigError,
    AIProviderDisabledError,
    AIProviderRequestError,
    AIProviderTimeoutError,
    AIResponseValidationError,
)

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

ClientFactory = Callable[
    [httpx.AsyncClient | None, float], AbstractAsyncContextManager[httpx.AsyncClient]
]

_PLACEHOLDER_KEYS = {"", "replace-with-your-api-key", "changeme"}


@asynccontextmanager
async def default_http_client(
    http_client: httpx.AsyncClient | None,
    timeout_seconds: float,
    *,
    follow_redirects: bool = False,
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield a caller-provided AsyncClient or manage a short-lived one."""
    if http_client is not None:
        yield http_client
        return

    async with httpx.AsyncClient(
        timeout=timeout_seconds, follow_redirects=follow_redirects
    ) as client:
        yield client


def _strip_markdown_fences(raw_text: str) -> str:
    """Strip optional ```json code fences returned by non-strict providers."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return text


class OpenAICompatibleLLMClient:
    """Reusable async client for OpenAI-compatible Chat Completions APIs (OpenAI, Groq, Gemini, vLLM)."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self.settings = settings
        self.http_client = http_client
        self._client_factory = client_factory or default_http_client

    def _ensure_ready(self) -> None:
        if not self.settings.AI_ENABLED:
            raise AIProviderDisabledError("AI features are disabled by configuration.")
        if self.settings.LLM_API_KEY.strip() in _PLACEHOLDER_KEYS:
            raise AIProviderConfigError("LLM_API_KEY is not configured.")
        if not self.settings.LLM_MODEL.strip():
            raise AIProviderConfigError("LLM_MODEL is not configured.")
        if not self.settings.LLM_API_BASE_URL.strip():
            raise AIProviderConfigError("LLM_API_BASE_URL is not configured.")

    def _build_response_format(
        self, response_schema: type[TModel], schema_name: str
    ) -> dict[str, Any]:
        if self.settings.LLM_RESPONSE_FORMAT_MODE == "json_object":
            return {"type": "json_object"}
        return {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": response_schema.model_json_schema(),
            },
        }

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[TModel],
        schema_name: str,
        temperature: float = 0.1,
    ) -> TModel:
        """Send a chat completion request and validate the structured JSON response."""
        self._ensure_ready()

        request_body = {
            "model": self.settings.LLM_MODEL,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": self._build_response_format(response_schema, schema_name),
        }
        headers = {
            "Authorization": f"Bearer {self.settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }

        attempts = max(1, 1 + self.settings.LLM_MAX_RETRIES)
        last_error: Exception | None = None

        for attempt in range(1, attempts + 1):
            try:
                async with self._client_factory(
                    self.http_client, self.settings.REQUEST_TIMEOUT_SECONDS
                ) as client:
                    response = await client.post(
                        self.settings.LLM_API_BASE_URL,
                        json=request_body,
                        headers=headers,
                    )
                    response.raise_for_status()
                    data = response.json()
                break
            except httpx.TimeoutException as exc:
                last_error = AIProviderTimeoutError(
                    f"LLM provider request timed out after {self.settings.REQUEST_TIMEOUT_SECONDS}s."
                )
                logger.warning("LLM timeout on attempt %d/%d", attempt, attempts)
                if attempt == attempts:
                    raise last_error from exc
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                last_error = AIProviderRequestError(
                    f"LLM provider returned HTTP {status_code}."
                )
                # Retry only transient rate-limit or server errors.
                if status_code not in {429, 500, 502, 503, 504} or attempt == attempts:
                    raise last_error from exc
                logger.warning("Transient LLM HTTP %d on attempt %d/%d", status_code, attempt, attempts)
            except httpx.HTTPError as exc:
                last_error = AIProviderRequestError(f"LLM network error: {exc}")
                if attempt == attempts:
                    raise last_error from exc
            await asyncio.sleep(0.25 * attempt)
        else:  # pragma: no cover - defensive guard
            if last_error is not None:
                raise last_error

        try:
            choices = data.get("choices") or []
            raw_content = choices[0]["message"]["content"]
            cleaned = _strip_markdown_fences(raw_content)
            return response_schema.model_validate_json(cleaned)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise AIResponseValidationError(
                f"LLM response failed structured validation: {exc}"
            ) from exc
