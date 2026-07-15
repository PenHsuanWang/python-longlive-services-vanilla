"""
Domain data models for the Vanilla Python Daemon.

All models are pure Python data structures with no I/O dependencies.
They serve as the core input/output contracts (Payload Schemas) that
flow through every layer of the hexagonal architecture.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    """
    Finite state machine definition for a single task's lifecycle.

    State transitions are enforced by the WorkerRunner and documented
    in design.md Section 3 (Task State Machine).
    """

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    RETRYING = "RETRYING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class JobPayload(BaseModel):
    """
    The core input contract for all tasks consumed from the queue.

    Represents a single unit of work pulled from the QueuePort. The
    ``task_type`` field determines which Handler in the HandlerRegistry
    will process this job. All values of ``task_type`` must be
    explicitly enumerated in the ``Literal`` annotation — open-ended
    strings are not permitted.

    :param job_id: Unique task identifier, used as Correlation ID across
        all log entries for this job.
    :param task_type: Routing key that maps to a concrete Handler class.
        Must be one of the explicitly declared Literal values.
    :param payload: Arbitrary key-value data carried by the task.
        Each Handler is responsible for validating its own payload structure.
    :param created_at: UTC timestamp of when the task was originally created.
    :param attempt: Zero-indexed retry counter managed by WorkerRunner.
        Incremented on each retry attempt before calling the Handler.
    """

    job_id: str = Field(..., min_length=1, description="Unique task ID / Correlation ID")
    task_type: Literal["process_data", "send_notification"] = Field(
        ...,
        description="Routing key — must match a registered Handler's task_type.",
    )
    payload: dict[str, Any] = Field(
        default_factory=dict,
        description="Handler-specific data payload.",
    )
    created_at: datetime = Field(
        ...,
        description="UTC creation timestamp of the task.",
    )
    attempt: int = Field(
        default=0,
        ge=0,
        description="Current retry attempt index (0 = first attempt).",
    )

    model_config = {"frozen": True}  # Immutable after construction
