from datetime import datetime
import os
import asyncio
import shutil
from db.models import AgentRepo   # change this line
from celery import Celery
from models.schemas import EvalJob, JobStatus, WSMessage

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
import logging

# Configure logging to see the debug output
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Set TrajectoryCapture logger to DEBUG for more details
logging.getLogger(__name__).setLevel(logging.DEBUG)

celery_app = Celery(
    "autoevalg",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

from celery.schedules import crontab

celery_app.conf.beat_schedule = {
    "clean-expired-repos-hourly": {
        "task": "workers.celery_app.clean_expired_repos",
        "schedule": crontab(minute=0),   # every hour at minute 0
        # or use "schedule": 3600.0 for every 3600 seconds
    },
}
celery_app.conf.timezone = "UTC"

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    worker_prefetch_multiplier=1,
)

@celery_app.task
def clean_expired_repos():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    db_url = os.getenv("DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://")
    engine = create_engine(db_url)
    Session = sessionmaker(engine)
    with Session() as session:
        expired = session.query(AgentRepo).filter(AgentRepo.expires_at < datetime.utcnow()).all()
        for repo in expired:
            shutil.rmtree(repo.extract_path, ignore_errors=True)
            session.delete(repo)
        session.commit()
    return len(expired)

@celery_app.task(bind=True, name="workers.run_eval_job")
def run_eval_job(self, job_dict: dict):
    """Celery task: run the full eval pipeline for a job."""
    from engine.graph import run_eval
    from engine.utils.otel import setup_otel

    setup_otel("autoevalg-worker")

    job = EvalJob(**job_dict)
    job.status = JobStatus.RUNNING

    # Persist running status
    _save_job_sync(job)

    # Broadcast fn pushes updates to WebSocket manager via Redis pub/sub
    def broadcast(msg: WSMessage):
        celery_app.backend.client.publish(
            f"ws:{job.id}",
            msg.model_dump_json(),
        )

    result_job = run_eval(job, broadcast_fn=broadcast)
    _save_job_sync(result_job)

    # Final broadcast
    broadcast(WSMessage(
        type="job_complete",
        job_id=result_job.id,
        data={"status": result_job.status, "pass_rate": result_job.pass_rate},
    ))

    return result_job.model_dump(mode="json")


def _save_job_sync(job: EvalJob):
    """Synchronously save job to Postgres from Celery worker."""
    import psycopg2
    import json
    from datetime import datetime

    db_url = os.getenv("DATABASE_URL", "")
    # Convert asyncpg URL to psycopg2
    db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")

    try:
        conn = psycopg2.connect(db_url)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO jobs (id, agent_path, n_runs, status, data, pass_rate, avg_latency_ms, error, created_at, completed_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                status = EXCLUDED.status,
                data = EXCLUDED.data,
                pass_rate = EXCLUDED.pass_rate,
                avg_latency_ms = EXCLUDED.avg_latency_ms,
                error = EXCLUDED.error,
                completed_at = EXCLUDED.completed_at
        """, (
            job.id,
            job.agent_path,
            job.n_runs,
            job.status,
            json.dumps(job.model_dump(mode="json")),
            job.pass_rate,
            job.avg_latency_ms,
            job.error,
            job.created_at,
            job.completed_at,
        ))
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"[worker] DB save error: {e}")
