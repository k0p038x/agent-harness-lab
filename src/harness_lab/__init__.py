"""Tiny educational agent harness."""

import logging

from harness_lab.clients.base import ModelClient, ModelResponse, ToolCall
from harness_lab.clients.fake import FakeLLMClient
from harness_lab.core.loop import AgentResult, run_agent
from harness_lab.observability import configure_logging
from harness_lab.tools.registry import Tool, ToolRegistry, default_registry

logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "AgentResult",
    "FakeLLMClient",
    "ModelClient",
    "ModelResponse",
    "Tool",
    "ToolCall",
    "ToolRegistry",
    "configure_logging",
    "default_registry",
    "run_agent",
]

__version__ = "0.1.0"
