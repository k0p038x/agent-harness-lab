"""OpenRouter client using the official OpenRouter Python SDK."""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from typing import Any

from harness_lab.clients.base import Message, ModelResponse, ToolCall, ToolSchema
from harness_lab.core.errors import ModelClientError
from harness_lab.observability import trace_observe

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "openai/gpt-4o-mini"

logger = logging.getLogger(__name__)


class OpenRouterClient:
    """Thin adapter from OpenRouter responses to the harness protocol."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        site_url: str | None = None,
        app_name: str | None = None,
    ):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ModelClientError("OPENROUTER_API_KEY is required for OpenRouter.")
        self.site_url = site_url or os.getenv("OPENROUTER_SITE_URL")
        self.app_name = app_name or os.getenv("OPENROUTER_APP_NAME")

        try:
            from openrouter import OpenRouter
        except ImportError as exc:
            raise ModelClientError(
                "The openrouter package is required. Run `pip install -e .`."
            ) from exc

        self._client = OpenRouter(
            api_key=self.api_key,
            http_referer=self.site_url or None,
            x_open_router_title=self.app_name or None,
        )
        logger.info(
            "Initialized OpenRouter client: base_url=%s site_url_set=%s app_name_set=%s",
            OPENROUTER_BASE_URL,
            bool(self.site_url),
            bool(self.app_name),
        )

    @staticmethod
    def default_model() -> str:
        return os.getenv("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL)

    @trace_observe(
        name="openrouter.complete",
        as_type="generation",
        capture_input=True,
        capture_output=True,
    )
    def complete(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSchema],
        *,
        model: str,
        temperature: float,
    ) -> ModelResponse:
        logger.info(
            "Sending OpenRouter chat completion request: model=%s messages=%d tools=%d",
            model,
            len(messages),
            len(tools),
        )
        try:
            sdk_response = self._client.chat.send(
                model=model,
                messages=list(messages),
                tools=list(tools),
                temperature=temperature,
                stream=False,
            )
        except Exception as exc:
            logger.exception("OpenRouter SDK request failed.")
            raise ModelClientError(f"OpenRouter SDK request failed: {exc}") from exc

        payload = _dump_sdk_response(sdk_response)
        logger.info(
            "OpenRouter chat completion succeeded: response_id=%s",
            payload.get("id", "unknown"),
        )
        return self._parse_response(payload)

    @staticmethod
    def _parse_response(payload: dict[str, Any]) -> ModelResponse:
        if error := payload.get("error"):
            logger.error("OpenRouter returned an error payload: error=%s", error)
            raise ModelClientError(f"OpenRouter returned an error: {error}")

        try:
            message = payload["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            logger.error("OpenRouter response missing chat message.")
            raise ModelClientError("OpenRouter response did not contain a chat message.") from exc

        try:
            tool_calls = tuple(
                ToolCall(
                    id=str(call.get("id", "")),
                    name=call["function"]["name"],
                    arguments=call["function"].get("arguments", "{}"),
                )
                for call in message.get("tool_calls") or []
            )
        except (KeyError, TypeError) as exc:
            logger.error("OpenRouter response contained malformed tool calls.")
            raise ModelClientError("OpenRouter response contained malformed tool calls.") from exc

        response = ModelResponse(content=message.get("content"), tool_calls=tool_calls)
        logger.info(
            "Parsed OpenRouter response: content_bytes=%d tool_calls=%d",
            len((response.content or "").encode("utf-8")),
            len(response.tool_calls),
        )
        return response


def _dump_sdk_response(response: Any) -> dict[str, Any]:
    if hasattr(response, "model_dump"):
        return response.model_dump(mode="json")
    if isinstance(response, dict):
        return response
    raise ModelClientError(
        f"Unsupported OpenRouter SDK response type: {type(response).__name__}"
    )
