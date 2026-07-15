"""
AppContainer — Dependency Injection container and resource lifecycle manager.

Manages the initialization and teardown of all external resources
(queue adapters, health writer) and wires them together for injection
into the WorkerRunner.
"""

from __future__ import annotations

import logging

from src.config.settings import Settings
from src.domain.ports import HealthWriterPort, QueuePort
from src.infrastructure.adapters.health_writer import DiskHealthWriter
from src.infrastructure.adapters.memory_queue import MemoryQueueAdapter

logger = logging.getLogger(__name__)


class AppContainer:
    """
    Central resource container implementing the Dependency Injection pattern.

    Owns the lifecycle of all Port adapters. The ``initialize()`` method
    must be called once at startup before the WorkerRunner begins, and
    ``close()`` must be called during graceful shutdown to release all
    resources without dangling connections.

    Usage::

        container = AppContainer(settings)
        await container.initialize()
        try:
            runner = WorkerRunner(container, registry)
            await runner.run()
        finally:
            await container.close()
    """

    def __init__(self, settings: Settings) -> None:
        """
        Construct the container with validated settings. No I/O is performed
        at construction time — all resource allocation is deferred to ``initialize()``.

        :param settings: Validated ``pydantic-settings`` configuration object.
        """
        self.settings = settings
        self._queue: QueuePort | None = None
        self._health_writer: HealthWriterPort | None = None

    @property
    def queue(self) -> QueuePort:
        """
        The active QueuePort adapter instance.

        :raises RuntimeError: If accessed before ``initialize()`` is called.
        """
        if self._queue is None:
            raise RuntimeError("AppContainer is not initialized. Call initialize() first.")
        return self._queue

    @property
    def health_writer(self) -> HealthWriterPort:
        """
        The active HealthWriterPort adapter instance.

        :raises RuntimeError: If accessed before ``initialize()`` is called.
        """
        if self._health_writer is None:
            raise RuntimeError("AppContainer is not initialized. Call initialize() first.")
        return self._health_writer

    async def initialize(self) -> None:
        """
        Allocate and warm up all managed resources.

        Creates adapter instances in the correct dependency order.
        This is the single point where concrete Adapter implementations
        are selected and wired to their Port interfaces.

        :raises Exception: Propagates any initialization errors — the Fail-Fast
            principle requires the caller (main.py) to catch and exit with code 1.
        """
        logger.info("Initializing AppContainer resources...")

        # Default: in-memory queue (zero external dependencies)
        # To use Redis Streams: replace with RedisQueueAdapter(self.settings)
        self._queue = MemoryQueueAdapter()

        self._health_writer = DiskHealthWriter(self.settings.health_file_path)

        logger.info(
            "AppContainer initialized.",
            extra={
                "queue_type": type(self._queue).__name__,
                "health_file": self.settings.health_file_path,
            },
        )

    async def close(self) -> None:
        """
        Release all managed resources in reverse initialization order.

        This method is idempotent — calling it multiple times is safe.
        All ``await`` calls must complete before this method returns,
        ensuring no dangling connections are left behind.
        """
        logger.info("Closing AppContainer resources...")
        if self._queue is not None:
            await self._queue.close()
            self._queue = None
        logger.info("AppContainer closed.")
