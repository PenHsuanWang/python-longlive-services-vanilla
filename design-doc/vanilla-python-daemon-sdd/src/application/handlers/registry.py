"""
Handler registry for routing ``JobPayload.task_type`` to concrete Handlers.

The registry acts as the routing table within the Application layer,
mapping string task type keys to their corresponding Handler instances.
"""

from __future__ import annotations

from .base import BaseHandler


class HandlerRegistry:
    """
    Maps ``task_type`` strings to registered ``BaseHandler`` instances.

    Handlers are registered at application startup (in ``main.py`` or
    ``AppContainer.initialize()``). Once registered, the ``WorkerRunner``
    calls ``resolve()`` for each incoming ``JobPayload`` to obtain the
    appropriate handler.

    This design allows new task types to be added by simply registering
    a new Handler subclass, without modifying the WorkerRunner loop.
    """

    def __init__(self) -> None:
        """Initialise an empty handler registry."""
        self._registry: dict[str, BaseHandler] = {}

    def register(self, handler: BaseHandler) -> None:
        """
        Add a handler instance to the registry under its declared ``task_type``.

        :param handler: A concrete ``BaseHandler`` instance. The handler's
            ``task_type`` class variable is used as the routing key.
        :raises ValueError: If a handler with the same ``task_type`` is already
            registered, preventing silent overwrites.
        """
        key = handler.task_type
        if key in self._registry:
            raise ValueError(
                f"Handler for task_type='{key}' is already registered. "
                "Overwriting is not permitted — check for duplicate registrations."
            )
        self._registry[key] = handler

    def resolve(self, task_type: str) -> BaseHandler:
        """
        Return the handler instance registered for the given ``task_type``.

        :param task_type: The routing key extracted from a ``JobPayload``.
        :return: The matching ``BaseHandler`` instance ready to call ``handle()``.
        :raises NotImplementedError: If no handler is registered for the given
            ``task_type``, signalling an unrecoverable routing error (→ DLQ).
        """
        try:
            return self._registry[task_type]
        except KeyError:
            raise NotImplementedError(
                f"No handler registered for task_type='{task_type}'. "
                "Register a handler in main.py or update the Literal definition "
                "in src/domain/models.py."
            ) from None

    @property
    def registered_types(self) -> list[str]:
        """
        Return the list of all currently registered task type keys.

        :return: A list of task type strings in registration order.
        """
        return list(self._registry.keys())
