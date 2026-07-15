"""
Domain Port abstractions (Interfaces) for the Vanilla Python Daemon.

These Abstract Base Classes define the outward-facing contracts between
the Application layer and the Infrastructure layer. They enforce the
Dependency Inversion Principle: the Application layer depends on these
abstractions, never on concrete I/O implementations.

IMPORTANT: This file MUST remain free of any I/O library imports.
Only stdlib ``abc`` is permitted here.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .models import JobPayload


class QueuePort(ABC):
    """
    Abstract interface for the task queue, decoupling WorkerRunner from
    any specific queue implementation (asyncio.Queue, Redis Streams, etc.).

    Concrete implementations live in ``src/infrastructure/adapters/``.
    The default implementation is ``MemoryQueueAdapter`` (zero external deps).
    An optional ``RedisQueueAdapter`` is provided for persistent, cross-restart
    task delivery.
    """

    @abstractmethod
    async def get(self) -> JobPayload:
        """
        Pull the next pending task from the queue, blocking until one arrives.

        :return: The next ``JobPayload`` ready for processing.
        :raises asyncio.CancelledError: If the queue is being shut down.
        """
        ...

    @abstractmethod
    async def put(self, job: JobPayload) -> None:
        """
        Push a task back onto the main queue (e.g., for requeue after retry
        delay, or for producer-side task injection).

        :param job: The task payload to enqueue.
        """
        ...

    @abstractmethod
    async def put_dlq(self, job: JobPayload) -> None:
        """
        Move an unprocessable task to the Dead Letter Queue (DLQ).

        Called by WorkerRunner when a task has exceeded ``max_retry_attempts``
        or encountered an unrecoverable exception (e.g., ValidationError).
        The task is preserved for manual inspection or offline reprocessing.

        :param job: The failed task payload to quarantine in the DLQ.
        """
        ...

    @abstractmethod
    async def close(self) -> None:
        """
        Release any resources held by the queue adapter.

        Called by AppContainer during graceful shutdown. Implementations
        must ensure all in-flight operations are either completed or
        cancelled cleanly before returning.
        """
        ...


class HealthWriterPort(ABC):
    """
    Abstract interface for the Liveness health indicator.

    Expresses the service's alive status without opening any HTTP port.
    The default implementation (``DiskHealthWriter``) updates the mtime of
    a local file, which is then checked by an external Shell script via
    a K8s Exec Probe.

    See design.md ADR-002 for the rationale behind this approach.
    """

    @abstractmethod
    def touch(self) -> None:
        """
        Signal that the service is alive by updating the health indicator.

        This method MUST be extremely lightweight and non-blocking, as it
        is called inside the main asyncio event loop after every successful
        task cycle. It MUST NOT perform any I/O that could block the loop.
        """
        ...
