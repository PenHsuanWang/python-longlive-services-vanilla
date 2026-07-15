"""
Daemon entrypoint — wires Dependency Injection and launches the event loop.

This module is intentionally thin. Its only responsibilities are:
1. Load and validate Settings (Fail-Fast on misconfiguration).
2. Build and initialize the AppContainer.
3. Register OS signal handlers.
4. Start the WorkerRunner event loop.
5. Guarantee AppContainer.close() is called on exit.

No business logic belongs here.
"""

from __future__ import annotations

import asyncio
import logging
import sys

from pydantic import ValidationError

from src.application.container import AppContainer
from src.application.handlers.registry import HandlerRegistry
from src.application.runner import WorkerRunner
from src.config.settings import Settings
from src.infrastructure.signal_handler import SignalHandler

# ── JSON Structured Logging Setup ─────────────────────────────────────────────
# Replace with a dedicated JSON formatter library if desired.
# For zero-dependency compliance, we use a simple custom formatter.


class _JSONFormatter(logging.Formatter):
    """Minimal single-line JSON log formatter for stdout consumption."""

    def format(self, record: logging.LogRecord) -> str:
        import json
        import datetime

        base = {
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
        }
        # Merge any extra fields passed via logger.info("...", extra={...})
        extra = {
            k: v
            for k, v in record.__dict__.items()
            if k not in logging.LogRecord("", 0, "", 0, "", (), None).__dict__
            and k not in {"message", "asctime"}
        }
        base.update(extra)
        return json.dumps(base, default=str, ensure_ascii=False)


def _configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JSONFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)


def _build_registry() -> HandlerRegistry:
    """
    Register all concrete task Handlers.

    Add your application-specific Handler registrations here.
    Each handler maps a ``task_type`` string to a business logic class.

    :return: A fully populated HandlerRegistry ready for use by WorkerRunner.
    """
    registry = HandlerRegistry()

    # Example: registry.register(ProcessDataHandler())
    # Example: registry.register(SendNotificationHandler())
    # TODO: Register concrete handlers as you implement them (Task-04)

    return registry


async def main() -> None:
    """
    Primary coroutine: initialise resources, run the worker, and shut down cleanly.

    Implements the lifecycle sequence from design.md Section 1.3 (Sequence Diagram):
    Settings → AppContainer.initialize → SignalHandler.register → WorkerRunner.run
    → shutdown_event → WorkerRunner.shutdown → AppContainer.close → exit 0.
    """
    _configure_logging()
    logger = logging.getLogger(__name__)

    # ── Step 1: Load and validate configuration (Fail-Fast) ───────────────────
    try:
        settings = Settings()
    except ValidationError as exc:
        logging.critical(
            "Configuration validation failed — aborting startup.",
            extra={"errors": exc.errors()},
        )
        sys.exit(1)

    logger.info("Service starting.", extra={"service": "vanilla-python-daemon"})

    # ── Step 2: Build registry (before container, as it has no I/O deps) ──────
    registry = _build_registry()

    # ── Step 3: Initialize the AppContainer ───────────────────────────────────
    container = AppContainer(settings)
    try:
        await container.initialize()
    except Exception as exc:
        logger.critical("AppContainer initialization failed.", extra={"error": str(exc)})
        sys.exit(1)

    # ── Step 4: Register signal handlers ──────────────────────────────────────
    loop = asyncio.get_running_loop()
    shutdown_event = asyncio.Event()
    SignalHandler.register(loop, shutdown_event)

    # ── Step 5: Start WorkerRunner and wait for shutdown signal ───────────────
    runner = WorkerRunner(container, registry)
    runner_task = loop.create_task(runner.run(), name="worker-runner")

    try:
        await shutdown_event.wait()
        logger.info("Shutdown event received — initiating graceful shutdown.")
        await runner.shutdown()
        await runner_task
    finally:
        await container.close()
        logger.info("Service shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())
