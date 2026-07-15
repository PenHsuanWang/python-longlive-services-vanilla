"""
MemoryQueueAdapter — asyncio.Queue-backed implementation of QueuePort.

The default, zero-external-dependency queue adapter. Tasks are held in
process memory. Note: tasks are lost on process restart (by design — see
design.md ADR-001 for the rationale and the RedisQueueAdapter alternative).
"""

from __future__ import annotations

import asyncio
import logging

from src.domain.models import JobPayload
from src.domain.ports import QueuePort

logger = logging.getLogger(__name__)


class MemoryQueueAdapter(QueuePort):
    """
    In-process, asyncio.Queue-backed implementation of the QueuePort interface.

    Provides separate main queue and Dead Letter Queue (DLQ) backed by
    ``asyncio.Queue`` instances. Thread-safe within a single asyncio event loop.

    This adapter is the default choice when task persistence across restarts
    is not required. For persistent, cross-restart task delivery, replace
    this adapter with ``RedisQueueAdapter`` in ``AppContainer.initialize()``.
    """

    def __init__(self, maxsize: int = 0) -> None:
        """
        Initialise the main queue and the DLQ.

        :param maxsize: Maximum number of items in the main queue.
            0 (default) means unlimited. When full, ``put()`` will block.
        """
        self._queue: asyncio.Queue[JobPayload] = asyncio.Queue(maxsize=maxsize)
        self._dlq: asyncio.Queue[JobPayload] = asyncio.Queue()

    async def get(self) -> JobPayload:
        """
        Pull the next task from the main queue, blocking until one is available.

        :return: The next pending ``JobPayload``.
        :raises asyncio.CancelledError: If the event loop is shut down while waiting.
        """
        return await self._queue.get()

    async def put(self, job: JobPayload) -> None:
        """
        Enqueue a task onto the main queue.

        Used by producers to inject tasks, or by the WorkerRunner to requeue
        a task after a retry delay.

        :param job: The task to enqueue.
        """
        await self._queue.put(job)
        logger.debug("Task enqueued.", extra={"job_id": job.job_id, "qsize": self._queue.qsize()})

    async def put_dlq(self, job: JobPayload) -> None:
        """
        Move a failed task to the Dead Letter Queue (DLQ).

        Tasks in the DLQ are preserved for manual inspection. In this
        in-memory implementation, they are held until the process exits.
        In production with Redis, the DLQ is a persistent Stream key.

        :param job: The failed task payload to quarantine.
        """
        await self._dlq.put(job)
        logger.warning(
            "Task moved to DLQ.",
            extra={"job_id": job.job_id, "task_type": job.task_type, "attempt": job.attempt},
        )

    async def close(self) -> None:
        """
        Release queue resources.

        For the in-memory implementation this is a no-op, but the method
        must be awaitable for interface compliance with adapters that hold
        real connections (e.g., RedisQueueAdapter).
        """
        remaining = self._queue.qsize()
        dlq_remaining = self._dlq.qsize()
        if remaining > 0 or dlq_remaining > 0:
            logger.warning(
                "Queue closed with unprocessed items.",
                extra={"main_queue_remaining": remaining, "dlq_remaining": dlq_remaining},
            )

    @property
    def qsize(self) -> int:
        """Return the current number of items in the main queue."""
        return self._queue.qsize()

    @property
    def dlq_size(self) -> int:
        """Return the current number of items in the Dead Letter Queue."""
        return self._dlq.qsize()
