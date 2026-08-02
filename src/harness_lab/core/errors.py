"""Error types used by the harness."""


class HarnessError(Exception):
    """Base class for expected harness failures."""


class ModelClientError(HarnessError):
    """The model client failed to produce a usable response."""


class MaxTurnsExceeded(HarnessError):
    """The loop reached its turn limit before a final answer."""


class ContextBudgetExceeded(HarnessError):
    """The approximate context budget was exceeded."""


class ToolValidationError(HarnessError):
    """A tool call was malformed or failed schema validation."""


class UnknownToolError(HarnessError):
    """The model asked for a tool that is not registered."""


class ToolExecutionError(HarnessError):
    """A registered tool failed while running."""


class ToolTimeoutError(ToolExecutionError):
    """A registered tool exceeded its timeout."""


class CheckpointError(HarnessError):
    """A checkpoint could not be read or written."""
