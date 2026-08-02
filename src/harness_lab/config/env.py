"""Minimal .env support without an external dependency."""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def load_dotenv(path: str | Path = ".env") -> bool:
    """Load KEY=VALUE pairs from a .env file when it exists.

    Existing process environment variables are preserved. This intentionally
    supports the common subset used by local service configuration: comments,
    blank lines, optional ``export``, and single/double quoted values.
    """

    env_path = Path(path)
    if not env_path.exists():
        logger.debug("No .env file found: path=%s", env_path)
        return False

    loaded = 0
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_line(raw_line)
        if parsed is None:
            continue

        key, value = parsed
        if key in os.environ:
            continue

        os.environ[key] = value
        loaded += 1

    logger.info("Loaded .env file: path=%s values=%d", env_path, loaded)
    return True


def _parse_env_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None

    if stripped.startswith("export "):
        stripped = stripped.removeprefix("export ").strip()

    key, separator, value = stripped.partition("=")
    if not separator:
        return None

    key = key.strip()
    if not key or not key.replace("_", "").isalnum() or key[0].isdigit():
        return None

    return key, _clean_value(value.strip())


def _clean_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]

    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    return value
