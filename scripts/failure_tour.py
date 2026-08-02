#!/usr/bin/env python3
"""Run four deterministic failure demos without model credits."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from harness_lab.clients.base import ToolCall
from harness_lab.clients.fake import FakeLLMClient
from harness_lab.config import load_dotenv
from harness_lab.core.checkpoint import CheckpointStore
from harness_lab.core.context import approximate_token_count
from harness_lab.core.errors import ContextBudgetExceeded
from harness_lab.core.loop import run_agent
from harness_lab.core.messages import system_message, user_message
from harness_lab.observability import configure_logging
from harness_lab.tools.registry import default_registry


TOUR_DIR = ROOT / ".harness_lab" / "failure-tour"


def main() -> int:
    load_dotenv()
    configure_logging(
        level=os.getenv("HARNESS_LAB_LOG_LEVEL", "WARNING"),
        log_file=os.getenv("HARNESS_LAB_LOG_FILE"),
    )
    if TOUR_DIR.exists():
        shutil.rmtree(TOUR_DIR)
    TOUR_DIR.mkdir(parents=True)

    print("agent-harness-lab failure tour")
    print("All token counts below are approximate.\n")
    context_overflow_demo()
    malformed_tool_call_demo()
    hanging_tool_demo()
    duplicate_side_effect_demo()
    return 0


def context_overflow_demo() -> None:
    print("1. Context overflow")
    messages = [
        system_message("You are a demo agent."),
        user_message("overflow " * 400),
    ]
    print(f"   estimated_tokens={approximate_token_count(messages)}")
    try:
        run_agent(
            client=FakeLLMClient([{"content": "This should not be reached."}]),
            messages=messages,
            model="fake-scripted-model",
            max_context_tokens=40,
            checkpoint_path=TOUR_DIR / "context-overflow.json",
        )
    except ContextBudgetExceeded as exc:
        print(f"   handled={exc}\n")


def malformed_tool_call_demo() -> None:
    print("2. Malformed tool call")
    result = run_agent(
        client=FakeLLMClient.malformed_tool_call_demo(),
        messages=[
            system_message("You are a demo agent."),
            user_message("Trigger a malformed tool call."),
        ],
        model="fake-scripted-model",
        checkpoint_path=TOUR_DIR / "malformed-tool-call.json",
    )
    tool_message = next(message for message in result.messages if message["role"] == "tool")
    print(f"   tool_result={tool_message['content']}")
    print(f"   final={result.final_answer}\n")


def hanging_tool_demo() -> None:
    print("3. Hanging tool")
    result = run_agent(
        client=FakeLLMClient.hanging_tool_demo(),
        messages=[
            system_message("You are a demo agent."),
            user_message("Run a command that should time out."),
        ],
        model="fake-scripted-model",
        checkpoint_path=TOUR_DIR / "hanging-tool.json",
    )
    tool_message = next(message for message in result.messages if message["role"] == "tool")
    print(f"   tool_result={tool_message['content']}")
    print(f"   final={result.final_answer}\n")


def duplicate_side_effect_demo() -> None:
    print("4. Crash/side-effect duplicate")
    registry = default_registry()
    ledger_path = TOUR_DIR / "email-ledger.jsonl"
    checkpoint_path = TOUR_DIR / "duplicate-side-effect.json"
    checkpoint = CheckpointStore(checkpoint_path)
    messages = [
        system_message("You are a demo agent."),
        user_message("Send one stub email."),
    ]
    checkpoint.save(messages, metadata={"phase": "before_tool"})

    call = ToolCall(
        id="fake_send_email",
        name="send_email_stub",
        arguments={
            "to": "reader@example.com",
            "subject": "Harness duplicate demo",
            "body": "This side effect is written to a local ledger.",
            "ledger_path": str(ledger_path),
        },
    )

    first = registry.execute(call)
    print(f"   first_side_effect={json.dumps(first, sort_keys=True)}")
    print("   simulated_crash=after side effect, before checkpoint records tool result")

    reloaded_messages = checkpoint.load_messages()
    second = registry.execute(call)
    print(f"   replayed_messages={len(reloaded_messages)}")
    print(f"   second_side_effect={json.dumps(second, sort_keys=True)}")
    print(f"   ledger_entries={_line_count(ledger_path)}")
    print(
        "   note=Full kill -9 automation is deferred in v0 to keep the tour "
        "portable; replaying from the stale checkpoint demonstrates the same "
        "duplicate side-effect risk.\n"
    )


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


if __name__ == "__main__":
    raise SystemExit(main())
