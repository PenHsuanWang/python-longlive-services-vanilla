"""
Abstract base class for all task Handlers in the Vanilla Python Daemon.

Each concrete Handler implements business logic for a specific ``task_type``.
Handlers are registered with the ``HandlerRegistry`` and dispatched by
the ``WorkerRunner``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from src.domain.models import JobPayload


class BaseHandler(ABC):
    """
    Contract that all task Handlers must fulfil.

    Subclasses MUST declare a ``task_type`` class variable matching one of
    the ``Literal`` values in ``JobPayload.task_type``. The HandlerRegistry
    uses this value as the routing key to resolve the correct handler.

    Example concrete implementation::

        class ProcessDataHandler(BaseHandler):
            task_type: ClassVar[str] = "process_data"

            async def handle(self, job: JobPayload) -> None:
                # business logic here
                ...
    """

    task_type: ClassVar[str]
    """Routing key — must match a value in ``JobPayload.task_type``."""

    @abstractmethod
    async def handle(self, job: JobPayload) -> None:
        """
        Execute the business logic for the given task payload.

        Pre-conditions (enforced by WorkerRunner before calling this method):
        - ``job.task_type`` matches this handler's ``task_type``.
        - ``job.attempt`` is within the configured retry limit.

        Post-conditions (caller expects after successful return):
        - All side effects (writes, notifications, etc.) have been applied.
        - No exception is raised on success.

        :param job: The task payload containing routing info and business data.
        :raises ConnectionError: On recoverable downstream connectivity issues
            (triggers exponential backoff retry in WorkerRunner).
        :raises ValueError: On unrecoverable payload validation errors
            (triggers immediate DLQ routing, no retry).
        """
        ...
