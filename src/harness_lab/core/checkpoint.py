"""Disk checkpointing for conversations and tool results."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from harness_lab.core.errors import CheckpointError
from harness_lab.observability import trace_observe

logger = logging.getLogger(__name__)


class CheckpointStore:
    """Writes an atomic JSON snapshot after each loop event."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    @trace_observe(
        name="checkpoint.save",
        as_type="span",
        capture_input=False,
        capture_output=False,
    )
    def save(
        self,
        messages: list[dict[str, Any]],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        payload = {
            "saved_at": datetime.now(UTC).isoformat(),
            "metadata": metadata or {},
            "messages": messages,
        }
        try:
            logger.debug(
                "Saving checkpoint: path=%s messages=%d metadata=%s",
                self.path,
                len(messages),
                metadata or {},
            )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp_path, self.path)
            logger.info("Saved checkpoint: path=%s messages=%d", self.path, len(messages))
        except OSError as exc:
            logger.exception("Failed to write checkpoint: path=%s", self.path)
            raise CheckpointError(f"Could not write checkpoint {self.path}: {exc}") from exc

    @trace_observe(
        name="checkpoint.load",
        as_type="span",
        capture_input=False,
        capture_output=False,
    )
    def load(self) -> dict[str, Any]:
        try:
            logger.info("Loading checkpoint: path=%s", self.path)
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            logger.info("Loaded checkpoint: path=%s", self.path)
            return payload
        except OSError as exc:
            logger.exception("Failed to read checkpoint: path=%s", self.path)
            raise CheckpointError(f"Could not read checkpoint {self.path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            logger.exception("Checkpoint is not valid JSON: path=%s", self.path)
            raise CheckpointError(f"Checkpoint {self.path} is not valid JSON.") from exc

    def load_messages(self) -> list[dict[str, Any]]:
        payload = self.load()
        messages = payload.get("messages")
        if not isinstance(messages, list):
            logger.error("Checkpoint missing messages list: path=%s", self.path)
            raise CheckpointError(f"Checkpoint {self.path} does not contain messages.")
        logger.info("Loaded checkpoint messages: path=%s messages=%d", self.path, len(messages))
        return messages
