"""Optional Langfuse tracing wrappers."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])

DISABLED_VALUES = {"0", "false", "no", "off", "disabled", "none"}
ENABLED_VALUES = {"1", "true", "yes", "on", "enabled", "langfuse"}


def trace_observe(
    *,
    name: str,
    as_type: str | None = None,
    capture_input: bool | None = None,
    capture_output: bool | None = None,
) -> Callable[[F], F]:
    """Decorate a function with Langfuse tracing when tracing is configured."""

    def decorator(func: F) -> F:
        observed_func: Callable[..., Any] | None = None

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            nonlocal observed_func
            if not langfuse_tracing_enabled():
                return func(*args, **kwargs)

            if observed_func is None:
                observed_func = _build_langfuse_observer(
                    func,
                    name=name,
                    as_type=as_type,
                    capture_input=capture_input,
                    capture_output=capture_output,
                )
            return observed_func(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator


def flush_traces() -> None:
    """Flush pending Langfuse spans when tracing is enabled."""

    if not langfuse_tracing_enabled():
        return

    try:
        from langfuse import get_client

        get_client().flush()
        logger.info("Flushed Langfuse traces.")
    except Exception as exc:
        logger.warning("Could not flush Langfuse traces: %s", exc)


def langfuse_tracing_enabled() -> bool:
    mode = os.getenv("HARNESS_LAB_TRACING", "auto").strip().lower()
    if mode in DISABLED_VALUES:
        return False
    if mode in ENABLED_VALUES:
        return _langfuse_credentials_present()
    if mode == "auto":
        return _langfuse_credentials_present()

    logger.warning("Unknown HARNESS_LAB_TRACING value: %s", mode)
    return False


def _langfuse_credentials_present() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def _build_langfuse_observer(
    func: F,
    *,
    name: str,
    as_type: str | None,
    capture_input: bool | None,
    capture_output: bool | None,
) -> Callable[..., Any]:
    try:
        from langfuse import observe
    except ImportError as exc:
        logger.warning("Langfuse tracing requested but langfuse is not installed: %s", exc)
        return func

    logger.info("Enabled Langfuse tracing for observation: name=%s type=%s", name, as_type)
    return observe(
        name=name,
        as_type=as_type,
        capture_input=capture_input,
        capture_output=capture_output,
    )(func)
