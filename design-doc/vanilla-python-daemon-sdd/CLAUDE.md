# CLAUDE.md — Project Constitution & Claude Code Directives
# Project: Vanilla Python Long-Lived Daemon

> **IMPORTANT**: This file is the **Single Source of Truth** for all AI Agents (Claude Code,
> Cursor, Windsurf, etc.) working on this project. Read this file FIRST before writing any code.

---

## Quick-Start Commands

```bash
# Install dependencies
uv sync --all-groups

# Run all tests (Claude must run this after every task to verify DoD)
uv run pytest tests/ -v --tb=short --cov=src --cov-report=term-missing

# Lint & format check (must pass before marking any task complete)
uv run ruff check src/ tests/
uv run ruff format --check src/ tests/

# Run the daemon locally
uv run python -m src.main
```

---

## Absolute Design Constraints (RED LINES — NEVER VIOLATE)

### 1. No Web Protocols
This is a pure background daemon. The following are **PERMANENTLY FORBIDDEN**:
- **HTTP servers**: FastAPI, Flask, Django, aiohttp, Starlette, uvicorn, gunicorn
- **HTTP clients used as servers**: httpx server mode
- **Metrics HTTP endpoints**: `prometheus_client.start_http_server()`
- **Task queue frameworks**: Celery, Dramatiq, RQ — use `asyncio.Queue` instead
- **ORMs**: SQLAlchemy, Tortoise-ORM — use native async drivers only

### 2. Hexagonal Architecture — Dependency Inversion (STRICT)
```
Entrypoint (main.py)
    ↓ depends on
Application Layer (application/)
    ↓ depends on
Domain Layer (domain/)  ← PURE: zero I/O imports allowed here
    ↑ implemented by
Infrastructure Layer (infrastructure/)
```
- `src/domain/` MUST contain ZERO imports of: `redis`, `asyncpg`, `oracledb`, `FastAPI`, or any I/O library.
- `src/application/` MUST NOT import directly from `src/infrastructure/`. Use Port interfaces only.
- `src/infrastructure/` is the ONLY place where concrete I/O libraries are used.

### 3. Daemon Red Lines
- **Graceful Shutdown**: MUST handle `SIGTERM` and `SIGINT`. Drain queue, wait for tasks (up to `GRACEFUL_TIMEOUT_SECONDS`), then exit with code `0`.
- **Fail-Fast**: Missing env vars → `ValidationError` → log CRITICAL → `sys.exit(1)`. Never start silently broken.
- **Async Safety**: Every background loop MUST have a top-level `try/except Exception` barrier. One failing task MUST NOT crash the process.
- **Health Check (No HTTP)**: Use `DiskHealthWriter` (mtime file touch). NEVER open an HTTP port for health.
- **Connection Pool**: Configure keep-alive/heartbeat. Background reconnect on disconnect. `await pool.close()` on shutdown.

---

## Allowed Dependencies (Minimal Footprint)

```toml
# Runtime — only add if absolutely necessary
pydantic-settings>=2.0  # Config validation (REQUIRED)
redis>=5.0              # Optional: Redis Streams queue adapter

# Dev only
pytest>=8.0
pytest-asyncio>=0.23.0
ruff>=0.4.0
```

If you need a library NOT listed above, **STOP and ask the user first**.

---

## Code Standards

### Python Version & Typing (3.12+)
```python
# FORBIDDEN
from typing import List, Dict, Union, Optional

# REQUIRED
def process(items: list[str], config: dict[str, int]) -> int | None: ...
```
- ALL public functions and methods MUST have complete type annotations.
- Use `|` for unions: `int | str`, `float | None`.
- Use built-in generics: `list[str]`, `dict[str, int]`, `tuple[int, ...]`.

### Naming (PEP 8)
- Variables/functions: `snake_case`
- Classes: `PascalCase`
- Constants: `UPPER_CASE`
- Line length: **88 characters** (Black standard)
- Imports: Standard Library → Third Party → Local Application

### Docstrings (Sphinx/reST — ALL public symbols)
```python
def calculate(value: int, factor: float) -> float:
    """
    Multiply value by factor to produce a weighted result.

    :param value: The raw integer input to transform.
    :param factor: The weight to apply to the value.
    :return: The weighted floating-point result.
    :raises ValueError: If factor is negative.
    """
```
- Describe "Why" and "What". NOT implementation details ("How").
- NEVER re-declare types already in the signature.

### Error Handling
- EAFP (`try/except`) over LBYL (`if/else`) for I/O and dict access.
- Guard clauses at entry points — return/raise early, no deep nesting.
- Always use `with` statements for resources (files, connections, locks).

---

## SDD Workflow — MANDATORY for Claude Code

### Before Writing Any Code
1. Read `requirements.md` — understand WHAT to build and WHY.
2. Read `design.md` — understand HOW: Port interfaces, Payload schemas, ADRs, state machine.
3. Read `tasks.md` — find the **current active task** and its `Allowed Modification Scope`.
4. Verify all Open Questions in `requirements.md` Section 4 are resolved `[x]` before starting.

### Single Source of Truth Rule
- SDD documents beat code. If they conflict, the SDD wins.
- To change architecture: propose the SDD change, get user approval, THEN change code.
- Never make code deviate from `design.md` Port interfaces or Payload schemas without approval.

### Scope Constraint (STRICT)
- For any task, ONLY modify files listed in its `Allowed Modification Scope`.
- If you need to touch a file outside scope, STOP, explain why, wait for explicit approval.

### Proof of Completion (DoD)
- A task is NEVER done without running its DoD commands from `tasks.md`.
- Report the FULL terminal output. Fix implementation (not tests) if tests fail.
- Target coverage: **≥ 95%** for all `src/domain/` and `src/application/` code.

---

## Project Structure Reference

```
vanilla-python-daemon-sdd/
├── CLAUDE.md              ← YOU ARE HERE (Single Source of Truth)
├── pyproject.toml         ← uv + Ruff config
├── .python-version        ← Python 3.12
├── .cursorrules           ← mirrors CLAUDE.md for Cursor/Windsurf
│
├── requirements.md        ← WHAT: behavioral specs (REQ-001 to REQ-004)
├── design.md              ← HOW: architecture, Port contracts, ADRs
├── tasks.md               ← STEPS: task list with DoD commands
├── architecture-diagrams.md ← UML + C4 diagrams
│
├── src/
│   ├── domain/            ← PURE: models.py, ports.py (zero I/O)
│   ├── application/       ← ORCHESTRATION: container.py, runner.py, handlers/
│   ├── infrastructure/    ← I/O ADAPTERS: adapters/, signal_handler.py
│   └── main.py            ← ENTRYPOINT: wires DI, starts loop
│
└── tests/
    ├── conftest.py        ← shared Mock fixtures
    ├── test_domain/       ← unit tests (no I/O, super fast)
    ├── test_application/  ← unit tests with mocked adapters
    └── test_integration/  ← end-to-end SIGTERM / lifecycle tests
```
