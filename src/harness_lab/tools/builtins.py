"""Demo tools used by the harness."""

from __future__ import annotations

import json
import logging
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from harness_lab.core.errors import ToolExecutionError, ToolTimeoutError
from harness_lab.observability import trace_observe

logger = logging.getLogger(__name__)


@trace_observe(
    name="tool.read_file",
    as_type="tool",
    capture_input=True,
    capture_output=False,
)
def read_file(path: str) -> dict[str, Any]:
    file_path = Path(path)
    logger.info("Reading file: path=%s", file_path)
    content = file_path.read_text(encoding="utf-8")
    logger.info("Read file: path=%s bytes=%d", file_path, len(content.encode("utf-8")))
    return {"path": str(file_path), "content": content}


@trace_observe(
    name="tool.write_file",
    as_type="tool",
    capture_input=False,
    capture_output=False,
)
def write_file(path: str, content: str) -> dict[str, Any]:
    file_path = Path(path)
    logger.info("Writing file: path=%s bytes=%d", file_path, len(content.encode("utf-8")))
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    logger.info("Wrote file: path=%s bytes=%d", file_path, len(content.encode("utf-8")))
    return {"path": str(file_path), "bytes": len(content.encode("utf-8"))}


@trace_observe(
    name="tool.run_shell",
    as_type="tool",
    capture_input=False,
    capture_output=False,
)
def run_shell(command: str, timeout_seconds: float = 5.0) -> dict[str, Any]:
    logger.info(
        "Running shell command: timeout_seconds=%s command_bytes=%d",
        timeout_seconds,
        len(command.encode("utf-8")),
    )
    logger.debug("Shell command text: %s", command)
    try:
        completed = subprocess.run(
            command,
            shell=True,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("Shell command timed out: timeout_seconds=%s", timeout_seconds)
        raise ToolTimeoutError(
            f"run_shell timed out after {timeout_seconds} seconds: {command}"
        ) from exc
    logger.info(
        "Shell command completed: exit_code=%d stdout_bytes=%d stderr_bytes=%d",
        completed.returncode,
        len(completed.stdout.encode("utf-8")),
        len(completed.stderr.encode("utf-8")),
    )
    return {
        "command": command,
        "exit_code": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


@trace_observe(
    name="tool.http_fetch",
    as_type="tool",
    capture_input=True,
    capture_output=False,
)
def http_fetch(url: str, timeout_seconds: float = 5.0, max_bytes: int = 4000) -> dict[str, Any]:
    safe_url = _redact_url(url)
    logger.info(
        "Fetching URL: url=%s timeout_seconds=%s max_bytes=%d",
        safe_url,
        timeout_seconds,
        max_bytes,
    )
    request = urllib.request.Request(url, headers={"User-Agent": "agent-harness-lab/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read(max_bytes + 1)
            truncated = len(body) > max_bytes
            body = body[:max_bytes]
            logger.info(
                "Fetched URL: url=%s status=%s bytes=%d truncated=%s",
                safe_url,
                response.status,
                len(body),
                truncated,
            )
            return {
                "url": url,
                "status": response.status,
                "content_type": response.headers.get("content-type"),
                "truncated": truncated,
                "body": body.decode("utf-8", errors="replace"),
            }
    except urllib.error.URLError as exc:
        logger.warning("URL fetch failed: url=%s error=%s", safe_url, exc)
        raise ToolExecutionError(f"http_fetch failed for {url}: {exc}") from exc


@trace_observe(
    name="tool.send_email_stub",
    as_type="tool",
    capture_input=False,
    capture_output=False,
)
def send_email_stub(
    to: str,
    subject: str,
    body: str,
    ledger_path: str = ".harness_lab/email_ledger.jsonl",
) -> dict[str, Any]:
    path = Path(ledger_path)
    logger.info("Recording email stub: ledger_path=%s to_set=%s subject_bytes=%d", path, bool(to), len(subject.encode("utf-8")))
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "sent_at": datetime.now(UTC).isoformat(),
        "to": to,
        "subject": subject,
        "body": body,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    logger.info("Recorded email stub: ledger_path=%s", path)
    return {"ledger_path": str(path), "entry": entry}


def _redact_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    redacted_query = "<redacted>" if parsed.query else ""
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, redacted_query, "")
    )
