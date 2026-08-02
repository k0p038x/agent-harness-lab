"""Logging configuration for command-line and embedded harness runs."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

DEFAULT_LOG_LEVEL = "INFO"
LOG_LEVEL_ENV = "HARNESS_LAB_LOG_LEVEL"
LOG_FILE_ENV = "HARNESS_LAB_LOG_FILE"


class UTCFormatter(logging.Formatter):
    """Format timestamps in UTC so logs are stable across runtime hosts."""

    converter = time.gmtime


def configure_logging(
    *,
    level: str | int | None = None,
    log_file: str | Path | None = None,
) -> None:
    """Configure the harness logger tree.

    The function is safe to call repeatedly; later calls replace prior handlers
    owned by the ``harness_lab`` logger.
    """

    resolved_level = _resolve_level(level or os.getenv(LOG_LEVEL_ENV, DEFAULT_LOG_LEVEL))
    logger = logging.getLogger("harness_lab")
    logger.handlers.clear()
    logger.setLevel(resolved_level)
    logger.propagate = False

    formatter = UTCFormatter(
        fmt="%(asctime)sZ %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.setLevel(resolved_level)
    logger.addHandler(stream_handler)

    resolved_log_file = log_file or os.getenv(LOG_FILE_ENV)
    if resolved_log_file:
        path = Path(resolved_log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.setLevel(resolved_level)
        logger.addHandler(file_handler)


def _resolve_level(level: str | int) -> int:
    if isinstance(level, int):
        return level
    value = level.upper()
    resolved = getattr(logging, value, None)
    if not isinstance(resolved, int):
        raise ValueError(f"Unknown log level: {level}")
    return resolved
