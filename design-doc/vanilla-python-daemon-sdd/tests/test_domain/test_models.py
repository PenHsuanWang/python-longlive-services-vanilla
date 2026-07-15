"""
Unit tests for src/domain/models.py (REQ-002 contract validation).

These tests verify the JobPayload and JobStatus contracts with zero I/O
or asyncio overhead — they run purely in-process memory.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.domain.models import JobPayload, JobStatus


class TestJobStatus:
    def test_all_expected_values_exist(self) -> None:
        assert JobStatus.PENDING == "PENDING"
        assert JobStatus.RUNNING == "RUNNING"
        assert JobStatus.RETRYING == "RETRYING"
        assert JobStatus.SUCCESS == "SUCCESS"
        assert JobStatus.FAILED == "FAILED"


class TestJobPayload:
    def _valid_payload(self, **overrides) -> dict:
        base = {
            "job_id": "job-001",
            "task_type": "process_data",
            "payload": {"key": "value"},
            "created_at": datetime.now(tz=timezone.utc),
            "attempt": 0,
        }
        base.update(overrides)
        return base

    # ── Happy Path ──────────────────────────────────────────────────────────

    def test_valid_construction_succeeds(self) -> None:
        job = JobPayload(**self._valid_payload())
        assert job.job_id == "job-001"
        assert job.task_type == "process_data"
        assert job.attempt == 0

    def test_default_attempt_is_zero(self) -> None:
        data = self._valid_payload()
        del data["attempt"]
        job = JobPayload(**data)
        assert job.attempt == 0

    def test_default_payload_is_empty_dict(self) -> None:
        data = self._valid_payload()
        del data["payload"]
        job = JobPayload(**data)
        assert job.payload == {}

    def test_known_task_type_send_notification(self) -> None:
        job = JobPayload(**self._valid_payload(task_type="send_notification"))
        assert job.task_type == "send_notification"

    # ── Edge Cases / Failure Paths ──────────────────────────────────────────

    def test_empty_job_id_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError, match="job_id"):
            JobPayload(**self._valid_payload(job_id=""))

    def test_unknown_task_type_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError, match="task_type"):
            JobPayload(**self._valid_payload(task_type="unknown_type"))

    def test_negative_attempt_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError, match="attempt"):
            JobPayload(**self._valid_payload(attempt=-1))

    def test_payload_is_immutable_frozen_model(self) -> None:
        job = JobPayload(**self._valid_payload())
        with pytest.raises(Exception):  # ValidationError or AttributeError depending on pydantic version
            job.job_id = "modified"  # type: ignore[misc]

    def test_model_copy_with_incremented_attempt(self) -> None:
        job = JobPayload(**self._valid_payload(attempt=0))
        retried = job.model_copy(update={"attempt": 1})
        assert retried.attempt == 1
        assert job.attempt == 0  # original unchanged


class TestPortsAreAbstract:
    """Verify Port ABCs cannot be directly instantiated."""

    def test_queue_port_is_abstract(self) -> None:
        from src.domain.ports import QueuePort
        with pytest.raises(TypeError):
            QueuePort()  # type: ignore[abstract]

    def test_health_writer_port_is_abstract(self) -> None:
        from src.domain.ports import HealthWriterPort
        with pytest.raises(TypeError):
            HealthWriterPort()  # type: ignore[abstract]
