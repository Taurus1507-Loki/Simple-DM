"""Worker process entrypoint:  python -m app.workers.run

Modes:
- Default (no REDIS_URL): poll the outbox and execute jobs in this process.
  Run several replicas for horizontal scale; SKIP LOCKED prevents double claims (Postgres).
- REDIS_URL set: act as the *dispatcher* only - claim due outbox rows and publish job ids
  to Celery; run `celery -A app.workers.celery_app worker` for consumers.

Graceful shutdown: SIGINT/SIGTERM finish the current job, then exit. Unfinished leased
jobs become claimable again after the lease expires.
"""

import logging
import os
import signal
import tempfile
import threading
import time

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.logging import configure_logging, log
from app.workers.jobs import claim_jobs, execute_job
from app.workers.maintenance import run_maintenance

logger = logging.getLogger("worker")
_stop = threading.Event()
HEARTBEAT_FILE = os.path.join(tempfile.gettempdir(), "commentlink-worker-heartbeat")  # liveness probe


def _handle_signal(signum, _frame) -> None:  # noqa: ANN001
    log(logger, logging.INFO, "shutdown requested", signal=signum)
    _stop.set()


def loop(stop: threading.Event = _stop, maintenance_every: float = 3600.0) -> None:
    s = get_settings()
    use_celery = bool(s.redis_url)
    publish = None
    if use_celery:
        from app.workers.celery_app import process_job

        publish = process_job.delay
    last_maintenance = 0.0
    log(logger, logging.INFO, "worker started", mode="celery-dispatcher" if use_celery else "inline")
    while not stop.is_set():
        if time.monotonic() - last_maintenance > maintenance_every:
            db = SessionLocal()
            try:
                run_maintenance(db)
            finally:
                db.close()
            last_maintenance = time.monotonic()
        db = SessionLocal()
        try:
            ids = claim_jobs(db)
        except Exception:  # noqa: BLE001 - DB outage: back off and retry, never crash-loop
            logger.exception("claim failed")
            ids = []
            stop.wait(5)
        finally:
            db.close()
        for job_id in ids:
            if publish:
                publish(str(job_id))  # at-least-once; lease guards against duplicate execution
            else:
                execute_job(job_id)
            if stop.is_set():
                break
        try:
            with open(HEARTBEAT_FILE, "w") as fh:
                fh.write(str(time.time()))
        except OSError:
            pass
        if not ids:
            stop.wait(s.worker_poll_interval_seconds)
    log(logger, logging.INFO, "worker stopped")


def start_inline_thread() -> threading.Thread:
    """DEV ONLY: run the worker loop in a daemon thread inside the API process."""
    t = threading.Thread(target=loop, kwargs={"maintenance_every": 600.0}, daemon=True, name="inline-worker")
    t.start()
    return t


if __name__ == "__main__":
    configure_logging(get_settings().log_level)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    loop()
