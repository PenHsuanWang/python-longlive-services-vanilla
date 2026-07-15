"""
WorkerRunner — the core asynchronous event loop for the daemon.

Implements the primary task processing lifecycle: pull → validate → dispatch
→ handle → retry/DLQ. Provides concurrency control via asyncio.Semaphore
and comprehensive exception barriers to prevent a single task failure from
crashing the service process.
"""

from __future__ import annotations

import asyncio
import logging
import math

from src.application.handlers.registry import HandlerRegistry
from src.domain.models import JobPayload

from .container import AppContainer

logger = logging.getLogger(__name__)

# Exception types that are considered recoverable (trigger exponential backoff retry)
_RECOVERABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
)

# Exception types that are unrecoverable (trigger immediate DLQ routing, no retry)
_UNRECOVERABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    ValueError,
    KeyError,
    NotImplementedError,
)


class WorkerRunner:
    """
    Manages the task processing lifecycle for the daemon service.

    Continuously pulls ``JobPayload`` items from the ``QueuePort``, dispatches
    them to the appropriate ``BaseHandler`` via the ``HandlerRegistry``, and
    applies retry/DLQ logic on failure. Concurrency is bounded by an
    ``asyncio.Semaphore`` initialized from ``Settings.queue_concurrency``.

    The runner is designed to be resilient: a single task failure or handler
    exception MUST NOT crash the runner loop or the service process.
    """

    def __init__(self, container: AppContainer, registry: HandlerRegistry) -> None:
        """
        Construct the WorkerRunner with pre-initialized dependencies.

        :param container: The fully initialized ``AppContainer`` providing
            queue and health writer access.
        :param registry: The populated ``HandlerRegistry`` routing task types
            to concrete Handlers.
        """
        self._container = container
        self._registry = registry
        self._is_running: bool = False
        self._semaphore: asyncio.Semaphore = asyncio.Semaphore(
            container.settings.queue_concurrency
        )
        self._active_tasks: set[asyncio.Task[None]] = set()

    async def run(self) -> None:
        """
        Start the main event loop and process tasks until shutdown is requested.

        Sets ``_is_running = True``, then continuously pulls tasks from the queue
        and dispatches each to ``_process_one()`` as a tracked asyncio Task.
        Exits cleanly once ``shutdown()`` is called and all active tasks finish.
        """
        self._is_running = True
        logger.info("WorkerRunner started.", extra={"concurrency": self._container.settings.queue_concurrency})

        loop = asyncio.get_running_loop()
        loop.set_exception_handler(self._global_exception_handler)

        try:
            while self._is_running:
                try:
                    job = await asyncio.wait_for(
                        self._container.queue.get(),
                        timeout=1.0,  # poll interval — allows shutdown check
                    )
                except asyncio.TimeoutError:
                    # No task available; loop back to check _is_running flag
                    continue

                task = loop.create_task(self._process_one(job), name=f"task-{job.job_id}")
                self._active_tasks.add(task)
                task.add_done_callback(self._active_tasks.discard)

        except asyncio.CancelledError:
            logger.info("WorkerRunner loop cancelled.")
        finally:
            await self._drain()

        logger.info("WorkerRunner stopped.")

    async def shutdown(self) -> None:
        """
        Signal the runner to stop accepting new tasks and begin draining.

        Sets ``_is_running = False``, which causes the main loop in ``run()``
        to exit after the current queue poll timeout. In-flight tasks are
        then awaited via ``_drain()``.
        """
        logger.info("Graceful shutdown initiated — stop accepting new tasks.")
        self._is_running = False

    async def _drain(self) -> None:
        """
        Wait for all in-flight asyncio Tasks to complete with a timeout.

        After the grace period (``GRACEFUL_TIMEOUT_SECONDS``), any remaining
        tasks are forcibly cancelled. The process will still exit with code 0
        to avoid K8s misinterpreting a forced shutdown as a crash.
        """
        if not self._active_tasks:
            return

        timeout = self._container.settings.graceful_timeout_seconds
        logger.info(
            "Draining in-flight tasks...",
            extra={"active_count": len(self._active_tasks), "timeout_seconds": timeout},
        )
        done, pending = await asyncio.wait(self._active_tasks, timeout=float(timeout))
        if pending:
            logger.warning(
                "Graceful timeout exceeded — force-cancelling remaining tasks.",
                extra={"cancelled_count": len(pending)},
            )
            for task in pending:
                task.cancel()

    async def _process_one(self, job: JobPayload) -> None:
        """
        Process a single task with exception barrier, retry, and DLQ routing.

        Applies the full state machine from design.md Section 3:
        PENDING → RUNNING → (SUCCESS | RETRYING* | FAILED → DLQ)

        :param job: The task payload pulled from the queue.
        """
        async with self._semaphore:
            log_ctx = {"job_id": job.job_id, "task_type": job.task_type, "attempt": job.attempt}
            logger.info("Task started.", extra=log_ctx)

            try:
                handler = self._registry.resolve(job.task_type)
            except NotImplementedError as exc:
                logger.error("Unroutable task_type — sending to DLQ.", extra={**log_ctx, "error": str(exc)})
                await self._container.queue.put_dlq(job)
                return

            await self._handle_with_retry(job, handler, log_ctx)

    async def _handle_with_retry(
        self,
        job: JobPayload,
        handler: object,
        log_ctx: dict[str, object],
    ) -> None:
        """
        Execute the handler with exponential backoff retry on recoverable errors.

        :param job: The task payload to process.
        :param handler: The resolved ``BaseHandler`` instance.
        :param log_ctx: Structured log context dict for consistent log fields.
        """
        max_attempts = self._container.settings.max_retry_attempts
        base_delay = self._container.settings.retry_base_delay_seconds
        current_job = job

        for attempt in range(max_attempts + 1):
            try:
                await handler.handle(current_job)  # type: ignore[attr-defined]
                logger.info("Task completed successfully.", extra={**log_ctx, "status": "SUCCESS"})
                self._container.health_writer.touch()
                return

            except _UNRECOVERABLE_EXCEPTIONS as exc:
                logger.error(
                    "Unrecoverable error — sending task to DLQ.",
                    extra={**log_ctx, "error": str(exc), "status": "FAILED"},
                )
                await self._container.queue.put_dlq(current_job)
                return

            except _RECOVERABLE_EXCEPTIONS as exc:
                if attempt >= max_attempts:
                    logger.error(
                        "Max retry attempts reached — sending task to DLQ.",
                        extra={**log_ctx, "error": str(exc), "status": "FAILED", "attempt": attempt},
                    )
                    await self._container.queue.put_dlq(current_job)
                    return

                delay = (2 ** attempt) * base_delay
                jitter = 0  # add random jitter if desired: import random; jitter = random.uniform(0, 0.5)
                wait = delay + jitter
                logger.warning(
                    "Recoverable error — will retry after backoff.",
                    extra={**log_ctx, "error": str(exc), "status": "RETRYING", "next_attempt": attempt + 1, "wait_seconds": round(wait, 2)},
                )
                await asyncio.sleep(wait)
                # Increment attempt counter for next try
                current_job = current_job.model_copy(update={"attempt": attempt + 1})

            except Exception as exc:
                # Catch-all barrier: log and route to DLQ rather than crash the loop
                logger.exception(
                    "Unexpected exception — sending task to DLQ.",
                    extra={**log_ctx, "error": str(exc), "status": "FAILED"},
                )
                await self._container.queue.put_dlq(current_job)
                return

    @staticmethod
    def _global_exception_handler(
        loop: asyncio.AbstractEventLoop,
        context: dict[str, object],
    ) -> None:
        """
        Global handler for unhandled asyncio exceptions.

        Logs the exception details without crashing the event loop.
        This acts as the last line of defence for any asyncio Tasks that
        raise exceptions outside of the normal processing pipeline.

        :param loop: The running event loop (provided by asyncio).
        :param context: Exception context dict provided by asyncio.
        """
        exc = context.get("exception")
        msg = context.get("message", "Unknown asyncio exception")
        logger.critical(
            "Unhandled asyncio exception caught by global handler.",
            extra={"message": msg, "exception": str(exc)},
        )
