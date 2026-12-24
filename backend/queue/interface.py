from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class QueuedJob:
    id: int
    queue_name: str
    job_type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    locked_by: str | None = None
    locked_at: datetime | None = None


class JobQueue(ABC):
    """Provider-independent background job queue interface.

    MVP uses PostgresJobQueue (FOR UPDATE SKIP LOCKED).
    At scale, swap in Redis/Celery without altering producer or worker logic.
    """

    @abstractmethod
    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        queue_name: str = "default",
        priority: int = 100,
        max_attempts: int = 3,
        delay_seconds: int = 0,
    ) -> int:
        raise NotImplementedError

    @abstractmethod
    def claim_next(self, worker_id: str, queue_name: str = "default") -> QueuedJob | None:
        raise NotImplementedError

    @abstractmethod
    def complete(self, job_id: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def fail(
        self,
        job_id: int,
        error: str,
        *,
        retry_delay_seconds: int = 60,
        permanent: bool = False,
    ) -> None:
        raise NotImplementedError
