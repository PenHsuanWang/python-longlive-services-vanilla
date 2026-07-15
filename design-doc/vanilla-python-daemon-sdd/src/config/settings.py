"""
Daemon configuration model using pydantic-settings.

All configuration is read exclusively from environment variables (or a .env
file in local development). Any missing required field causes a ValidationError
at startup — implementing the Fail-Fast principle defined in CLAUDE.md.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Strong-typed configuration for the Vanilla Python Daemon.

    All fields are sourced from environment variables. Fields without a
    ``default`` value are **required** — the service will refuse to start
    if they are absent or malformed (Fail-Fast principle).

    Environment variable names are case-insensitive. A ``.env`` file in the
    project root is loaded automatically in local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Concurrency ──────────────────────────────────────────────────────────
    queue_concurrency: int = Field(
        default=5,
        ge=1,
        le=100,
        description=(
            "Maximum number of tasks processed concurrently. "
            "Controls the asyncio.Semaphore upper bound in WorkerRunner."
        ),
    )

    # ── Graceful Shutdown ─────────────────────────────────────────────────────
    graceful_timeout_seconds: int = Field(
        default=10,
        ge=1,
        description=(
            "Seconds to wait for in-flight tasks to complete after SIGTERM. "
            "Tasks still running after this period are force-cancelled."
        ),
    )

    # ── Retry ─────────────────────────────────────────────────────────────────
    max_retry_attempts: int = Field(
        default=3,
        ge=0,
        description=(
            "Maximum number of retry attempts for recoverable exceptions "
            "(ConnectionError, TimeoutError). After exhaustion, the task is "
            "moved to the Dead Letter Queue (DLQ)."
        ),
    )
    retry_base_delay_seconds: float = Field(
        default=1.0,
        gt=0.0,
        description=(
            "Base delay in seconds for exponential backoff. "
            "Delay for attempt N = 2^N × base_delay."
        ),
    )

    # ── Health Check (Disk File — No HTTP) ────────────────────────────────────
    health_file_path: str = Field(
        default="/tmp/service_healthy",
        description=(
            "Path to the health marker file. WorkerRunner calls Path.touch() "
            "on this file after each successful task cycle, updating its mtime. "
            "External K8s Exec Probe checks the mtime via check_health.sh."
        ),
    )
