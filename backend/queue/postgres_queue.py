from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.db.models import BackgroundJob
from backend.db.session import is_postgres
from backend.queue.interface import JobQueue, QueuedJob


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PostgresJobQueue(JobQueue):
    """PostgreSQL-native queue using FOR UPDATE SKIP LOCKED (with SQLite dev fallback)."""

    def __init__(self, session: Session) -> None:
        self.session = session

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
        run_after = _utcnow() + timedelta(seconds=max(0, delay_seconds))
        job = BackgroundJob(
            queue_name=queue_name,
            job_type=job_type,
            payload=payload,
            status="pending",
            priority=priority,
            attempts=0,
            max_attempts=max_attempts,
            run_after=run_after,
        )
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return int(job.id)

    def claim_next(self, worker_id: str, queue_name: str = "default") -> QueuedJob | None:
        now = _utcnow()
        bind = self.session.get_bind()

        if is_postgres(bind):
            claim_sql = text(
                """
                WITH candidate AS (
                    SELECT id
                    FROM background_jobs
                    WHERE queue_name = :queue_name
                      AND status = 'pending'
                      AND run_after <= :now
                    ORDER BY priority ASC, run_after ASC, id ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                UPDATE background_jobs j
                SET status = 'running',
                    attempts = j.attempts + 1,
                    locked_by = :worker_id,
                    locked_at = :now,
                    updated_at = :now
                FROM candidate
                WHERE j.id = candidate.id
                RETURNING j.id, j.queue_name, j.job_type, j.payload,
                          j.attempts, j.max_attempts, j.locked_by, j.locked_at
                """
            )
            row = self.session.execute(
                claim_sql,
                {"queue_name": queue_name, "worker_id": worker_id, "now": now},
            ).mappings().first()
            self.session.commit()
            if not row:
                return None
            return QueuedJob(
                id=int(row["id"]),
                queue_name=row["queue_name"],
                job_type=row["job_type"],
                payload=row["payload"] or {},
                attempts=int(row["attempts"]),
                max_attempts=int(row["max_attempts"]),
                locked_by=row["locked_by"],
                locked_at=row["locked_at"],
            )

        # SQLite dev/test fallback
        stmt = (
            select(BackgroundJob)
            .where(
                BackgroundJob.queue_name == queue_name,
                BackgroundJob.status == "pending",
                BackgroundJob.run_after <= now,
            )
            .order_by(
                BackgroundJob.priority.asc(),
                BackgroundJob.run_after.asc(),
                BackgroundJob.id.asc(),
            )
            .limit(1)
        )
        job = self.session.execute(stmt).scalar_one_or_none()
        if job is None:
            return None

        job.status = "running"
        job.attempts += 1
        job.locked_by = worker_id
        job.locked_at = now
        job.updated_at = now
        self.session.commit()
        return QueuedJob(
            id=int(job.id),
            queue_name=job.queue_name,
            job_type=job.job_type,
            payload=job.payload or {},
            attempts=int(job.attempts),
            max_attempts=int(job.max_attempts),
            locked_by=job.locked_by,
            locked_at=job.locked_at,
        )

    def complete(self, job_id: int) -> None:
        job = self.session.get(BackgroundJob, job_id)
        if job is None:
            return
        job.status = "completed"
        job.locked_at = None
        job.locked_by = None
        job.updated_at = _utcnow()
        self.session.commit()

    def fail(
        self,
        job_id: int,
        error: str,
        *,
        retry_delay_seconds: int = 60,
        permanent: bool = False,
    ) -> None:
        job = self.session.get(BackgroundJob, job_id)
        if job is None:
            return
        now = _utcnow()
        job.last_error = error[:4000]
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        if permanent or job.attempts >= job.max_attempts:
            job.status = "dead"
        else:
            job.status = "pending"
            job.run_after = now + timedelta(seconds=max(0, retry_delay_seconds))
        self.session.commit()
