"""
SignalHandler — SIGTERM and SIGINT listener for graceful shutdown.

Registers OS signal handlers on the asyncio event loop so the WorkerRunner
can drain in-flight tasks before the process exits. This is essential for
K8s Pod eviction scenarios where SIGTERM precedes a hard SIGKILL.
"""

from __future__ import annotations

import asyncio
import logging
import signal

logger = logging.getLogger(__name__)


class SignalHandler:
    """
    Registers POSIX signal listeners that trigger an asyncio shutdown event.

    Used by ``main.py`` to wire OS signals to the ``WorkerRunner.shutdown()``
    method. Supports both SIGTERM (K8s Pod eviction) and SIGINT (Ctrl+C
    during local development).
    """

    @staticmethod
    def register(
        loop: asyncio.AbstractEventLoop,
        shutdown_event: asyncio.Event,
    ) -> None:
        """
        Attach SIGTERM and SIGINT handlers to the given event loop.

        When either signal is received, ``shutdown_event.set()`` is called,
        which wakes up ``main.py``'s ``asyncio.wait`` and begins the graceful
        shutdown sequence.

        :param loop: The running asyncio event loop to register signals on.
        :param shutdown_event: The shared asyncio Event that main.py waits on.
            Setting this event initiates the shutdown sequence.
        """

        def _handle_signal(sig: signal.Signals) -> None:
            logger.info(
                "Shutdown signal received.",
                extra={"signal": sig.name},
            )
            shutdown_event.set()

        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, _handle_signal, sig)

        logger.info(
            "Signal handlers registered.",
            extra={"signals": ["SIGTERM", "SIGINT"]},
        )
