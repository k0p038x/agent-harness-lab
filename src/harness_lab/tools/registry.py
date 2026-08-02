"""Tool registration, schema exposure, and lightweight argument validation."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harness_lab.clients.base import ToolCall
from harness_lab.core.errors import (
    HarnessError,
    ToolExecutionError,
    ToolValidationError,
    UnknownToolError,
)
from harness_lab.observability import trace_observe
from harness_lab.tools.builtins import (
    http_fetch,
    read_file,
    run_shell,
    send_email_stub,
    write_file,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]

    def schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self, tools: list[Tool] | None = None):
        self._tools: dict[str, Tool] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool
        logger.debug("Registered tool: tool_name=%s", tool.name)

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values()]

    @trace_observe(
        name="tool.execute",
        as_type="tool",
        capture_input=True,
        capture_output=False,
    )
    def execute(self, call: ToolCall) -> Any:
        logger.info("Executing tool: tool_call_id=%s tool_name=%s", call.id, call.name)
        tool = self._tools.get(call.name)
        if tool is None:
            logger.warning("Unknown tool requested: tool_call_id=%s tool_name=%s", call.id, call.name)
            raise UnknownToolError(f"Unknown tool: {call.name}")
        arguments = self._parse_arguments(call)
        self._validate_arguments(tool, arguments)
        try:
            result = tool.func(**arguments)
            logger.info("Tool executed successfully: tool_call_id=%s tool_name=%s", call.id, call.name)
            return result
        except HarnessError:
            logger.warning("Tool raised harness error: tool_call_id=%s tool_name=%s", call.id, call.name)
            raise
        except Exception as exc:
            logger.exception("Tool execution crashed: tool_call_id=%s tool_name=%s", call.id, call.name)
            raise ToolExecutionError(f"{tool.name} failed: {exc}") from exc

    @staticmethod
    def _parse_arguments(call: ToolCall) -> dict[str, Any]:
        if isinstance(call.arguments, dict):
            return dict(call.arguments)
        if not isinstance(call.arguments, str):
            raise ToolValidationError(
                f"Tool call {call.id} arguments must be a JSON object or string."
            )
        try:
            parsed = json.loads(call.arguments or "{}")
        except json.JSONDecodeError as exc:
            logger.warning("Tool arguments are invalid JSON: tool_call_id=%s tool_name=%s", call.id, call.name)
            raise ToolValidationError(
                f"Tool call {call.id} arguments are not valid JSON: {exc.msg}"
            ) from exc
        if not isinstance(parsed, dict):
            logger.warning("Tool arguments are not an object: tool_call_id=%s tool_name=%s", call.id, call.name)
            raise ToolValidationError(f"Tool call {call.id} arguments must be an object.")
        return parsed

    @staticmethod
    def _validate_arguments(tool: Tool, arguments: dict[str, Any]) -> None:
        schema = tool.parameters
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        missing = sorted(required - set(arguments))
        if missing:
            logger.warning("Tool missing required arguments: tool_name=%s missing=%s", tool.name, missing)
            raise ToolValidationError(
                f"{tool.name} missing required argument(s): {', '.join(missing)}"
            )

        if schema.get("additionalProperties") is False:
            extras = sorted(set(arguments) - set(properties))
            if extras:
                logger.warning("Tool received unknown arguments: tool_name=%s extras=%s", tool.name, extras)
                raise ToolValidationError(
                    f"{tool.name} got unknown argument(s): {', '.join(extras)}"
                )

        for name, value in arguments.items():
            expected = properties.get(name, {}).get("type")
            if expected and not _matches_json_type(value, expected):
                logger.warning(
                    "Tool argument type mismatch: tool_name=%s argument=%s expected=%s actual=%s",
                    tool.name,
                    name,
                    expected,
                    type(value).__name__,
                )
                raise ToolValidationError(
                    f"{tool.name}.{name} expected {expected}, got {type(value).__name__}"
                )


def _matches_json_type(value: Any, expected: str | list[str]) -> bool:
    expected_types = expected if isinstance(expected, list) else [expected]
    return any(_matches_single_json_type(value, expected_type) for expected_type in expected_types)


def _matches_single_json_type(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    return True


def default_registry() -> ToolRegistry:
    return ToolRegistry(
        [
            Tool(
                name="read_file",
                description="Read a UTF-8 text file from disk.",
                parameters={
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                func=read_file,
            ),
            Tool(
                name="write_file",
                description="Write UTF-8 text to disk, creating parent directories.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
                func=write_file,
            ),
            Tool(
                name="run_shell",
                description="Run a shell command with a timeout and return output.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string"},
                        "timeout_seconds": {"type": "number"},
                    },
                    "required": ["command"],
                    "additionalProperties": False,
                },
                func=run_shell,
            ),
            Tool(
                name="http_fetch",
                description="Fetch a URL using the Python standard library.",
                parameters={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string"},
                        "timeout_seconds": {"type": "number"},
                        "max_bytes": {"type": "integer"},
                    },
                    "required": ["url"],
                    "additionalProperties": False,
                },
                func=http_fetch,
            ),
            Tool(
                name="send_email_stub",
                description="Record an email in a JSONL ledger instead of sending it.",
                parameters={
                    "type": "object",
                    "properties": {
                        "to": {"type": "string"},
                        "subject": {"type": "string"},
                        "body": {"type": "string"},
                        "ledger_path": {"type": "string"},
                    },
                    "required": ["to", "subject", "body"],
                    "additionalProperties": False,
                },
                func=send_email_stub,
            ),
        ]
    )
