"""Approximate context budgeting helpers.

This deliberately uses a rough character heuristic. Production systems should
use the tokenizer for the target model.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from typing import Any

from harness_lab.core.errors import ContextBudgetExceeded

logger = logging.getLogger(__name__)


def approximate_token_count(messages: Sequence[dict[str, Any]]) -> int:
    """Estimate token count by serialized length, roughly 4 chars per token."""

    serialized = json.dumps(list(messages), ensure_ascii=True)
    return max(1, len(serialized) // 4)


def enforce_context_budget(
    messages: Sequence[dict[str, Any]],
    *,
    max_context_tokens: int | None,
) -> int:
    """Return approximate token count or raise when over budget."""

    count = approximate_token_count(messages)
    if max_context_tokens is not None and count > max_context_tokens:
        logger.warning(
            "Context budget exceeded: estimated_tokens=%d max_context_tokens=%d",
            count,
            max_context_tokens,
        )
        raise ContextBudgetExceeded(
            "Approximate context budget exceeded: "
            f"{count} tokens estimated, limit is {max_context_tokens}. "
            "This estimate is intentionally rough."
        )
    logger.debug(
        "Context budget checked: estimated_tokens=%d max_context_tokens=%s",
        count,
        max_context_tokens if max_context_tokens is not None else "disabled",
    )
    return count
