"""The readable core agent loop."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harness_lab.clients.base import ModelClient
from harness_lab.core.checkpoint import CheckpointStore
from harness_lab.core.context import enforce_context_budget
from harness_lab.core.errors import HarnessError, MaxTurnsExceeded
from harness_lab.core.messages import assistant_message, tool_result_message
from harness_lab.observability import trace_observe
from harness_lab.tools.registry import ToolRegistry, default_registry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentResult:
    final_answer: str
    messages: list[dict[str, Any]]
    turns: int


@trace_observe(
    name="agent.run",
    as_type="agent",
    capture_input=False,
    capture_output=False,
)
def run_agent(
    *,
    client: ModelClient,
    messages: list[dict[str, Any]],
    model: str,
    temperature: float = 0.0,
    registry: ToolRegistry | None = None,
    max_turns: int = 8,
    max_context_tokens: int | None = 4000,
    checkpoint_path: str | Path | None = None,
) -> AgentResult:
    """Run model/tool turns until the model returns a final answer."""

    registry = registry or default_registry()
    checkpoint = CheckpointStore(checkpoint_path) if checkpoint_path else None
    logger.info(
        "Agent loop starting: model=%s max_turns=%d max_context_tokens=%s checkpoint=%s messages=%d",
        model,
        max_turns,
        max_context_tokens if max_context_tokens is not None else "disabled",
        checkpoint_path or "disabled",
        len(messages),
    )

    if checkpoint:
        checkpoint.save(messages, metadata={"phase": "start"})

    for turn in range(1, max_turns + 1):
        logger.info("Agent turn started: turn=%d", turn)
        approximate_tokens = enforce_context_budget(
            messages,
            max_context_tokens=max_context_tokens,
        )
        logger.debug(
            "Requesting model completion: turn=%d model=%s tools=%d messages=%d",
            turn,
            model,
            len(registry.schemas()),
            len(messages),
        )
        response = client.complete(
            messages,
            registry.schemas(),
            model=model,
            temperature=temperature,
        )
        logger.info(
            "Model completion received: turn=%d content_bytes=%d tool_calls=%d",
            turn,
            len((response.content or "").encode("utf-8")),
            len(response.tool_calls),
        )

        messages.append(assistant_message(response.content, response.tool_calls))
        if checkpoint:
            checkpoint.save(
                messages,
                metadata={
                    "phase": "assistant",
                    "turn": turn,
                    "approximate_tokens": approximate_tokens,
                },
            )

        if not response.tool_calls:
            logger.info("Agent loop completed: turns=%d final_answer_bytes=%d", turn, len((response.content or "").encode("utf-8")))
            return AgentResult(
                final_answer=response.content or "",
                messages=messages,
                turns=turn,
            )

        for call in response.tool_calls:
            logger.info("Tool call requested: turn=%d tool_call_id=%s tool_name=%s", turn, call.id, call.name)
            tool_content = _execute_tool_as_message_content(registry, call)
            messages.append(tool_result_message(call.id, call.name, tool_content))
            if checkpoint:
                checkpoint.save(
                    messages,
                    metadata={
                        "phase": "tool",
                        "turn": turn,
                        "tool_call_id": call.id,
                        "tool_name": call.name,
                    },
                )

    logger.error("Agent loop exceeded max turns: max_turns=%d", max_turns)
    raise MaxTurnsExceeded(f"Agent did not finish within {max_turns} turns.")


def _execute_tool_as_message_content(registry: ToolRegistry, call: Any) -> str:
    try:
        result = registry.execute(call)
        payload = {"ok": True, "result": result}
        logger.info("Tool call completed: tool_call_id=%s tool_name=%s", call.id, call.name)
    except HarnessError as exc:
        payload = {
            "ok": False,
            "error_type": exc.__class__.__name__,
            "error": str(exc),
        }
        logger.warning(
            "Tool call failed: tool_call_id=%s tool_name=%s error_type=%s error=%s",
            call.id,
            call.name,
            exc.__class__.__name__,
            exc,
        )
    return json.dumps(payload, ensure_ascii=True)
