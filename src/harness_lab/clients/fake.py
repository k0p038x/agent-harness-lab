"""Deterministic model client for demos and tests."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from typing import Any

from harness_lab.clients.base import Message, ModelResponse, ToolCall, ToolSchema

logger = logging.getLogger(__name__)


class FakeLLMClient:
    """A scripted client that returns one response per model call."""

    def __init__(self, script: Iterable[ModelResponse | dict[str, Any]]):
        self._script = [self._coerce_step(step) for step in script]
        self.calls = 0
        logger.info("Initialized fake model client: script_steps=%d", len(self._script))

    def complete(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSchema],
        *,
        model: str,
        temperature: float,
    ) -> ModelResponse:
        del messages, tools, model, temperature
        if self.calls >= len(self._script):
            logger.warning("Fake model client script exhausted: calls=%d", self.calls)
            return ModelResponse(content="Fake client script is exhausted.")
        response = self._script[self.calls]
        self.calls += 1
        logger.info(
            "Fake model response returned: call=%d content_bytes=%d tool_calls=%d",
            self.calls,
            len((response.content or "").encode("utf-8")),
            len(response.tool_calls),
        )
        return response

    @classmethod
    def basic_demo(cls) -> "FakeLLMClient":
        return cls(
            [
                ModelResponse(
                    content="I will inspect the task file first.",
                    tool_calls=(
                        ToolCall(
                            id="fake_read_task",
                            name="read_file",
                            arguments={"path": "examples/basic_task.md"},
                        ),
                    ),
                ),
                ModelResponse(
                    content="I will leave a small deterministic artifact.",
                    tool_calls=(
                        ToolCall(
                            id="fake_write_note",
                            name="write_file",
                            arguments={
                                "path": ".harness_lab/fake-output.txt",
                                "content": (
                                    "Fake agent run complete. This file proves the "
                                    "tool path executed without model credits.\n"
                                ),
                            },
                        ),
                    ),
                ),
                ModelResponse(
                    content=(
                        "Final answer: read the task, wrote "
                        ".harness_lab/fake-output.txt, and stopped."
                    )
                ),
            ]
        )

    @classmethod
    def malformed_tool_call_demo(cls) -> "FakeLLMClient":
        return cls(
            [
                ModelResponse(
                    content="I will intentionally call a tool with malformed args.",
                    tool_calls=(
                        ToolCall(
                            id="fake_bad_args",
                            name="read_file",
                            arguments='{"path": 42}',
                        ),
                    ),
                ),
                ModelResponse(
                    content=(
                        "Final answer: the harness converted the malformed call "
                        "into a tool error message instead of crashing."
                    )
                ),
            ]
        )

    @classmethod
    def hanging_tool_demo(cls) -> "FakeLLMClient":
        return cls(
            [
                ModelResponse(
                    content="I will run a command that exceeds its timeout.",
                    tool_calls=(
                        ToolCall(
                            id="fake_hanging_shell",
                            name="run_shell",
                            arguments={
                                "command": (
                                    "python3 -c \"import time; time.sleep(2); "
                                    "print('done')\""
                                ),
                                "timeout_seconds": 0.2,
                            },
                        ),
                    ),
                ),
                ModelResponse(
                    content=(
                        "Final answer: the shell timeout was surfaced as a "
                        "tool result."
                    )
                ),
            ]
        )

    @classmethod
    def email_demo(cls, ledger_path: str) -> "FakeLLMClient":
        return cls(
            [
                ModelResponse(
                    content="I will record a stub email side effect.",
                    tool_calls=(
                        ToolCall(
                            id="fake_send_email",
                            name="send_email_stub",
                            arguments={
                                "to": "reader@example.com",
                                "subject": "Harness demo",
                                "body": "This is a ledger-only email stub.",
                                "ledger_path": ledger_path,
                            },
                        ),
                    ),
                ),
                ModelResponse(content="Final answer: email stub recorded.")
            ]
        )

    @staticmethod
    def _coerce_step(step: ModelResponse | dict[str, Any]) -> ModelResponse:
        if isinstance(step, ModelResponse):
            return step
        calls = tuple(
            ToolCall(
                id=call.get("id", f"fake_call_{index}"),
                name=call["name"],
                arguments=call.get("arguments", {}),
            )
            for index, call in enumerate(step.get("tool_calls", []), start=1)
        )
        return ModelResponse(content=step.get("content"), tool_calls=calls)
