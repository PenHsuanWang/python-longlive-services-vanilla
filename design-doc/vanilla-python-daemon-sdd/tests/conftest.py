"""
Shared pytest fixtures for the Vanilla Python Daemon test suite.

Provides reusable Mock adapters and factory functions used across
unit and integration tests.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.config.settings import Settings
from src.domain.models import JobPayload
from src.domain.ports import HealthWriterPort, QueuePort


# ── Fixture: minimal valid Settings ──────────────────────────────────────────

@pytest.fixture()
def test_settings(tmp_path) -> Settings:
    """
    Return a Settings instance with test-safe values.

    Uses a tmp_path-based health file so tests don't pollute /tmp.
    """
    return Settings(
        queue_concurrency=2,
        graceful_timeout_seconds=5,
        max_retry_attempts=2,
        retry_base_delay_seconds=0.01,  # Fast retries in tests
        health_file_path=str(tmp_path / "test_healthy"),
    )


# ── Fixture: mock QueuePort ───────────────────────────────────────────────────

@pytest.fixture()
def mock_queue() -> AsyncMock:
    """Return an AsyncMock that satisfies the QueuePort interface."""
    queue = AsyncMock(spec=QueuePort)
    queue.get = AsyncMock()
    queue.put = AsyncMock()
    queue.put_dlq = AsyncMock()
    queue.close = AsyncMock()
    return queue


# ── Fixture: mock HealthWriterPort ────────────────────────────────────────────

@pytest.fixture()
def mock_health_writer() -> MagicMock:
    """Return a MagicMock that satisfies the HealthWriterPort interface."""
    writer = MagicMock(spec=HealthWriterPort)
    writer.touch = MagicMock()
    return writer


# ── Factory: JobPayload ───────────────────────────────────────────────────────

@pytest.fixture()
def make_job():
    """Factory fixture for creating ``JobPayload`` instances in tests."""

    def _make(
        job_id: str = "test-job-001",
        task_type: str = "process_data",
        payload: dict | None = None,
        attempt: int = 0,
    ) -> JobPayload:
        return JobPayload(
            job_id=job_id,
            task_type=task_type,  # type: ignore[arg-type]
            payload=payload or {},
            created_at=datetime.now(tz=timezone.utc),
            attempt=attempt,
        )

    return _make
