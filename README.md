# agent-harness-lab

`agent-harness-lab` is a tiny, from-scratch agent harness for a learning post.
It is intentionally not a production framework.

The point is to make the core loop visible:

1. Send messages and tool schemas to a model.
2. Record the assistant response.
3. Execute requested tool calls.
4. Append tool results.
5. Repeat until the model gives a final answer or the turn budget is exhausted.

The repo also makes common failures reproducible: context overflow, malformed
tool calls, hanging tools, and duplicate side effects after a crash.

## What Is An Agent Harness?

An agent harness is the software around the model. The model predicts the next
assistant message. The harness owns the control loop, tool registry, validation,
timeouts, checkpoints, context budgeting, provider adapter, and crash behavior.

That surrounding system is where many real agent failures come from. This repo
keeps the harness small enough to read in one sitting.

## Quickstart With Fake Client

The fake client is deterministic and does not need API credits.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
harness-lab run examples/basic_task.md --client fake
```

Expected behavior:

- The harness reads `examples/basic_task.md`.
- It writes `.harness_lab/fake-output.txt`.
- It writes `.harness_lab/checkpoint.json`.
- It prints a short final answer.

You can also run without installing the package:

```bash
PYTHONPATH=src python3 -m harness_lab.cli run examples/basic_task.md --client fake
```

## OpenRouter Setup

The OpenRouter adapter uses the official OpenRouter Python SDK behind the
harness's provider-neutral `ModelClient` interface. The model is selected by CLI
flag or environment variable, so switching providers through OpenRouter does not
change harness code.

```bash
cp .env.example .env
```

Then set `OPENROUTER_API_KEY` in `.env`:

```dotenv
OPENROUTER_API_KEY=...
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_SITE_URL=https://example.com
OPENROUTER_APP_NAME=agent-harness-lab
```

The CLI loads `.env` automatically before reading environment-backed defaults.
Existing shell exports still win over values from `.env`.

```bash
harness-lab run examples/basic_task.md --client openrouter
```

To switch models, pass any OpenRouter model id without changing code:

```bash
harness-lab run examples/basic_task.md --client openrouter --model "anthropic/..."
```

If `OPENROUTER_MODEL` is unset, the repo defaults to `openai/gpt-4o-mini`.
Tool schemas are passed on every model request.

## Logging

The CLI configures standard-library logging for the `harness_lab` logger tree.
Logs go to stderr by default and include UTC timestamps, level, logger name, and
event details.

```bash
harness-lab run examples/basic_task.md --client fake --log-level INFO
harness-lab run examples/basic_task.md --client fake --log-level DEBUG --log-file .harness_lab/run.log
```

You can also configure logging with environment variables:

```bash
export HARNESS_LAB_LOG_LEVEL=DEBUG
export HARNESS_LAB_LOG_FILE=.harness_lab/run.log
```

The logs cover run startup and completion, model calls, context checks,
checkpoint reads/writes, tool registration, tool validation, tool execution,
OpenRouter request outcomes, and expected failures. Sensitive values are avoided
in normal logs: API keys are never logged, tool content is summarized by byte
counts, shell command text is only emitted at `DEBUG`, and fetched URLs have
query strings redacted.

## Langfuse Tracing

The harness has optional Langfuse tracing through the Langfuse Python SDK. The
SDK is OpenTelemetry-based, but this repo integrates through Langfuse's
decorator API instead of raw OpenTelemetry. That keeps the code small while still
giving nested traces for the custom harness loop and local tools.

Tracing is enabled automatically when both Langfuse credentials are present:

```dotenv
HARNESS_LAB_TRACING=auto
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

You can force it off:

```dotenv
HARNESS_LAB_TRACING=disabled
```

When enabled, traces include:

- `agent.run`
- `openrouter.complete`
- `checkpoint.save`
- `checkpoint.load`
- `tool.execute`
- built-in tool spans such as `tool.read_file` and `tool.write_file`

The model generation span captures model request/response data. Tool spans avoid
capturing bulky or sensitive values such as file contents, shell command text,
and email bodies.

### Local Langfuse

You can run Langfuse locally with Docker Compose:

```bash
python3 scripts/langfuse_local.py up
```

The script clones Langfuse into `.context/langfuse`, creates a local Langfuse
`.env` file if one does not already exist, starts the Docker Compose stack, and
waits for `http://localhost:3000`.

Useful commands:

```bash
python3 scripts/langfuse_local.py status
python3 scripts/langfuse_local.py logs
python3 scripts/langfuse_local.py down
python3 scripts/langfuse_local.py up --update
```

After the UI is available, create the first local account and project, create
project API keys, and add them to this repo's `.env`:

```dotenv
HARNESS_LAB_TRACING=auto
LANGFUSE_BASE_URL=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
```

## Failure Tour

Run the deterministic failure tour:

```bash
python3 scripts/failure_tour.py
```

It demonstrates:

- Context overflow using an approximate token budget.
- Malformed tool-call arguments converted into a tool error result.
- A shell command timing out.
- A duplicate email side effect when a crash happens after the side effect but
  before the checkpoint records the tool result.

The duplicate demo uses `send_email_stub`, which writes JSONL entries to a local
ledger instead of sending email. Full `kill -9` automation is deferred in v0 so
the tour stays portable, but the replay uses the same failure shape: stale
checkpoint, repeated side effect.

## Components

| File | Production concern it represents |
| --- | --- |
| `src/harness_lab/clients/base.py` | Provider-neutral model interface |
| `src/harness_lab/clients/openrouter.py` | Provider adapter and environment config |
| `src/harness_lab/clients/fake.py` | Deterministic tests and demos |
| `src/harness_lab/core/loop.py` | Agent control loop and stop conditions |
| `src/harness_lab/tools/registry.py` | Tool schemas, lookup, validation, execution |
| `src/harness_lab/tools/builtins.py` | Side effects, shell timeouts, file and HTTP tools |
| `src/harness_lab/core/context.py` | Approximate context budgeting |
| `src/harness_lab/core/checkpoint.py` | Disk recovery boundary |
| `src/harness_lab/config/env.py` | Local `.env` loading |
| `src/harness_lab/observability/logging.py` | Logging configuration |
| `src/harness_lab/observability/tracing.py` | Optional Langfuse tracing |
| `scripts/failure_tour.py` | Reproducible failure cases |
| `scripts/langfuse_local.py` | Local Langfuse Docker Compose helper |

## Non-Goals

- No web UI.
- No vector memory.
- No multi-agent orchestration.
- No complex planner.
- No production sandbox.

This is the smallest useful harness for explaining why model calls are only one
part of building reliable agents.
