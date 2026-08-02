"""Command-line entry point for the tiny harness."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import Any

from harness_lab.clients.base import ModelClient
from harness_lab.clients.fake import FakeLLMClient
from harness_lab.clients.openrouter import OpenRouterClient
from harness_lab.config import load_dotenv
from harness_lab.core.checkpoint import CheckpointStore
from harness_lab.core.loop import AgentResult, run_agent
from harness_lab.core.messages import system_message, user_message
from harness_lab.observability import configure_logging, flush_traces

logger = logging.getLogger("harness_lab.cli")

DEFAULT_SYSTEM_PROMPT = (
    "You are a compact teaching agent. Use tools when helpful, keep actions "
    "small, and stop with a final answer when done."
)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(prog="harness-lab")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run a task through the harness")
    run_parser.add_argument("task_file", help="Markdown or text file containing the task")
    run_parser.add_argument("--client", choices=["fake", "openrouter"], default="fake")
    run_parser.add_argument("--model", help="Model name. Defaults depend on the client.")
    run_parser.add_argument("--temperature", type=float, default=0.0)
    run_parser.add_argument("--max-turns", type=int, default=8)
    run_parser.add_argument(
        "--log-level",
        default=os.getenv("HARNESS_LAB_LOG_LEVEL", "INFO"),
        help="Logging level: DEBUG, INFO, WARNING, ERROR, or CRITICAL.",
    )
    run_parser.add_argument(
        "--log-file",
        default=os.getenv("HARNESS_LAB_LOG_FILE"),
        help="Optional path for writing logs in addition to stderr.",
    )
    run_parser.add_argument(
        "--max-context-tokens",
        type=int,
        default=4000,
        help="Approximate token budget. Set to 0 to disable.",
    )
    run_parser.add_argument(
        "--checkpoint",
        default=".harness_lab/checkpoint.json",
        help="Checkpoint JSON path. Set to empty string to disable.",
    )
    run_parser.add_argument(
        "--resume",
        action="store_true",
        help="Load messages from the checkpoint instead of starting from the task file.",
    )

    args = parser.parse_args(argv)
    if args.command == "run":
        return _run(args)
    parser.error(f"unknown command: {args.command}")
    return 2


def _run(args: argparse.Namespace) -> int:
    configure_logging(level=args.log_level, log_file=args.log_file)
    checkpoint_path = args.checkpoint or None

    logger.info(
        "Starting harness run: client=%s task_file=%s resume=%s checkpoint=%s",
        args.client,
        args.task_file,
        args.resume,
        checkpoint_path or "disabled",
    )
    messages = _load_initial_messages(args, checkpoint_path)
    client, model = _build_client(args)
    max_context_tokens = _resolve_context_budget(args)
    logger.info(
        "Configured run: model=%s temperature=%s max_turns=%d max_context_tokens=%s",
        model,
        args.temperature,
        args.max_turns,
        max_context_tokens if max_context_tokens is not None else "disabled",
    )

    result = run_agent(
        client=client,
        messages=messages,
        model=model,
        temperature=args.temperature,
        max_turns=args.max_turns,
        max_context_tokens=max_context_tokens,
        checkpoint_path=checkpoint_path,
    )

    _print_result(result, checkpoint_path)
    logger.info(
        "Harness run completed: turns=%d final_answer_bytes=%d",
        result.turns,
        len(result.final_answer.encode("utf-8")),
    )
    flush_traces()
    return 0


def _load_initial_messages(
    args: argparse.Namespace,
    checkpoint_path: str | None,
) -> list[dict[str, Any]]:
    if args.resume:
        return _load_checkpoint_messages(checkpoint_path)
    return _load_task_messages(args.task_file)


def _load_checkpoint_messages(checkpoint_path: str | None) -> list[dict[str, Any]]:
    if not checkpoint_path:
        logger.error("Resume requested without a checkpoint path.")
        raise SystemExit("--resume requires --checkpoint")

    messages = CheckpointStore(checkpoint_path).load_messages()
    logger.info("Loaded checkpoint messages: count=%d", len(messages))
    return messages


def _load_task_messages(task_file: str) -> list[dict[str, Any]]:
    task_text = Path(task_file).read_text(encoding="utf-8")
    logger.info(
        "Loaded task file: path=%s bytes=%d",
        task_file,
        len(task_text.encode("utf-8")),
    )
    return [system_message(DEFAULT_SYSTEM_PROMPT), user_message(task_text)]


def _build_client(args: argparse.Namespace) -> tuple[ModelClient, str]:
    if args.client == "fake":
        return FakeLLMClient.basic_demo(), args.model or "fake-scripted-model"
    return OpenRouterClient(), args.model or OpenRouterClient.default_model()


def _resolve_context_budget(args: argparse.Namespace) -> int | None:
    if args.max_context_tokens <= 0:
        return None
    return args.max_context_tokens


def _print_result(result: AgentResult, checkpoint_path: str | None) -> None:
    print(result.final_answer)
    print(f"turns={result.turns}")
    if checkpoint_path:
        print(f"checkpoint={checkpoint_path}")


if __name__ == "__main__":
    raise SystemExit(main())
