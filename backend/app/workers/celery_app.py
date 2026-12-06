"""Optional Celery transport (used when REDIS_URL is set).

Postgres remains the durable source of truth (outbox rows + leases); Redis only
carries job ids. Losing Redis loses nothing: unacknowledged jobs are re-claimed
when their lease expires.
"""

import uuid

from celery import Celery

from app.core.config import get_settings

_s = get_settings()
celery = Celery("commentlink", broker=_s.redis_url, backend=None)
celery.conf.update(
    task_acks_late=True,  # ack after execution; crash => redelivery
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # fairness across tenants
    task_default_queue="commentlink",
    broker_connection_retry_on_startup=True,
)


@celery.task(name="commentlink.process_job")
def process_job(job_id: str) -> None:
    from app.workers.jobs import execute_job

    execute_job(uuid.UUID(job_id))
