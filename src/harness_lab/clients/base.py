"""Model-client protocol and normalized response types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence

Message = Mapping[str, Any]
ToolSchema = Mapping[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A normalized function/tool call from a chat model."""

    id: str
    name: str
    arguments: str | Mapping[str, Any]


@dataclass(frozen=True)
class ModelResponse:
    """A normalized assistant response."""

    content: str | None = None
    tool_calls: tuple[ToolCall, ...] = ()


class ModelClient(Protocol):
    """Minimal interface the harness needs from any model provider."""

    def complete(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSchema],
        *,
        model: str,
        temperature: float,
    ) -> ModelResponse:
        """Return the next assistant response for the conversation."""
