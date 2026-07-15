"""
DiskHealthWriter — mtime-based implementation of HealthWriterPort.

Expresses Liveness by touching a local file, allowing external monitors
(K8s Exec Probe / Shell script) to verify the service is alive by checking
the file's modification time. No HTTP port is opened.

See design.md ADR-002 for the full rationale behind this approach.
"""

from __future__ import annotations

import logging
from pathlib import Path

from src.domain.ports import HealthWriterPort

logger = logging.getLogger(__name__)


class DiskHealthWriter(HealthWriterPort):
    """
    Updates a file's mtime on the local disk to signal service liveness.

    The external K8s Exec Probe runs ``check_health.sh``, which reads the
    file's mtime and fails if it exceeds the configured maximum age threshold.
    This pattern requires zero network I/O and no HTTP server dependency.

    The file is created automatically on first ``touch()`` if it does not exist.
    """

    def __init__(self, file_path: str) -> None:
        """
        Initialise the writer with the target health file path.

        :param file_path: Absolute or relative path to the health marker file.
            The parent directory must exist and the process must have write
            permission. Default: ``/tmp/service_healthy`` (from Settings).
        """
        self._path: Path = Path(file_path)
        self._ensure_file_exists()

    def _ensure_file_exists(self) -> None:
        """
        Create the health marker file if it does not already exist.

        Called once at initialization so K8s Liveness Probe does not fail
        immediately on service startup before the first task cycle completes.
        """
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.touch(exist_ok=True)
            logger.info("Health marker file ready.", extra={"path": str(self._path)})
        except OSError as exc:
            logger.critical(
                "Cannot create health marker file. Liveness probe will fail.",
                extra={"path": str(self._path), "error": str(exc)},
            )

    def touch(self) -> None:
        """
        Update the health marker file's modification time to ``now``.

        This method is called by ``WorkerRunner._handle_with_retry()`` after
        each successful task completion, and after each empty-queue poll cycle.
        It MUST be extremely lightweight (a single ``os.utime`` syscall) and
        must never block the asyncio event loop.

        :raises OSError: If the file system write fails (e.g., disk full).
            The caller should log and continue rather than crash the loop.
        """
        try:
            self._path.touch()
        except OSError as exc:
            logger.error(
                "Failed to update health marker file mtime.",
                extra={"path": str(self._path), "error": str(exc)},
            )
