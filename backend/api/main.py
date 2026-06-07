import os
import json
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
import uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, delete
import redis.asyncio as aioredis
import zipfile
import shutil
import tempfile
from fastapi import File, UploadFile, Form, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from db.database import get_session
from db.models import AgentRepo
from datetime import datetime, timedelta

AGENT_REPO_DIR = os.getenv("AGENT_REPO_DIR", "/app/agent_repos")
os.makedirs(AGENT_REPO_DIR, exist_ok=True)
MAX_ZIP_SIZE = 50 * 1024 * 1024  # 50 MB

from db.database import init_db, get_session
from db.models import JobRecord
from models.schemas import (
    EvalJob, JobStatus, JobSubmitRequest, WSMessage
)
from engine.utils.otel import setup_otel


API_KEY = os.getenv("API_KEY", "dev-secret-key")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

redis_client: aioredis.Redis = None


AGENT_REPO_DIR = os.getenv("AGENT_REPO_DIR", "/app/agent_repos")
os.makedirs(AGENT_REPO_DIR, exist_ok=True)

# Simple in‑memory store for repo_id -> extract_path (use DB/Redis in production)
repo_registry: dict[str, str] = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    await init_db()
    redis_client = await aioredis.from_url(REDIS_URL, decode_responses=True)
    setup_otel("autoevalg-api")
    yield
    await redis_client.close()


app = FastAPI(title="AutoEval-G API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return x_api_key


# ── Jobs ──────────────────────────────────────────────────────────────────────

@app.post("/jobs", dependencies=[Depends(verify_api_key)])
async def submit_job(
    req: JobSubmitRequest,
    db: AsyncSession = Depends(get_session),
):
    if req.agent_path is None and req.agent_repo_id is None:
        raise HTTPException(400, "Either agent_path or agent_repo_id must be provided")

    actual_agent_path = req.agent_path
    if req.agent_repo_id:
        # Verify repo exists and not expired
        result = await db.execute(
            select(AgentRepo).where(AgentRepo.id == req.agent_repo_id)
        )
        repo = result.scalar_one_or_none()
        if not repo:
            raise HTTPException(404, "Agent repo not found or expired")
        # Store marker that worker will understand
        actual_agent_path = f"REPO:{req.agent_repo_id}:{req.entry_point}"

    job = EvalJob(agent_path=actual_agent_path, n_runs=req.n_runs)

    record = JobRecord(
        id=job.id,
        agent_path=job.agent_path,
        n_runs=job.n_runs,
        status=JobStatus.PENDING,
        data=job.model_dump(mode="json"),
        created_at=job.created_at,
    )
    db.add(record)
    await db.commit()

    # Dispatch to Celery
    from workers.celery_app import run_eval_job
    run_eval_job.delay(job.model_dump(mode="json"))

    return {"job_id": job.id, "status": JobStatus.PENDING}


@app.get("/jobs/{job_id}", dependencies=[Depends(verify_api_key)])
async def get_job(job_id: str, db: AsyncSession = Depends(get_session)):
    result = await db.execute(select(JobRecord).where(JobRecord.id == job_id))
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(404, "Job not found")
    return record.data


@app.get("/jobs", dependencies=[Depends(verify_api_key)])
async def list_jobs(db: AsyncSession = Depends(get_session)):
    result = await db.execute(
        select(JobRecord).order_by(JobRecord.created_at.desc()).limit(50)
    )
    records = result.scalars().all()
    return [
        {
            "id": r.id,
            "agent_path": r.agent_path,
            "status": r.status,
            "pass_rate": r.pass_rate,
            "avg_latency_ms": r.avg_latency_ms,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "error": r.error,
        }
        for r in records
    ]


@app.delete("/jobs/{job_id}", dependencies=[Depends(verify_api_key)])
async def delete_job(job_id: str, db: AsyncSession = Depends(get_session)):
    """Delete a single job by ID."""
    result = await db.execute(select(JobRecord).where(JobRecord.id == job_id))
    record = result.scalar_one_or_none()
    
    if not record:
        raise HTTPException(404, "Job not found")
    
    # Delete the job record
    await db.execute(delete(JobRecord).where(JobRecord.id == job_id))
    await db.commit()
    
    # Optionally: Clean up any related data in Redis
    # Clear any pub/sub channels for this job
    await redis_client.delete(f"ws:{job_id}")
    
    # Optionally: Publish a deletion event (if you want to notify WebSocket clients)
    await redis_client.publish(f"ws:{job_id}", json.dumps({
        "type": "job_deleted",
        "job_id": job_id
    }))
    
    return {"message": "Job deleted successfully", "id": job_id}


@app.delete("/jobs", dependencies=[Depends(verify_api_key)])
async def delete_multiple_jobs(
    job_ids: list[str],  # This will come from the request body
    db: AsyncSession = Depends(get_session)
):
    """Delete multiple jobs at once."""
    if not job_ids:
        raise HTTPException(400, "No job IDs provided")
    
    # Delete all matching jobs
    result = await db.execute(
        delete(JobRecord).where(JobRecord.id.in_(job_ids))
    )
    await db.commit()
    
    # Clean up Redis channels for deleted jobs
    for job_id in job_ids:
        await redis_client.delete(f"ws:{job_id}")
        await redis_client.publish(f"ws:{job_id}", json.dumps({
            "type": "job_deleted",
            "job_id": job_id
        }))
    
    return {
        "message": f"Deleted {result.rowcount} jobs",
        "deleted_count": result.rowcount
    }


@app.delete("/jobs/cleanup/old", dependencies=[Depends(verify_api_key)])
async def cleanup_old_jobs(
    days_old: int = 30,
    db: AsyncSession = Depends(get_session)
):
    """Delete jobs older than specified days."""
    cutoff_date = datetime.utcnow().replace(tzinfo=None) - __import__('datetime').timedelta(days=days_old)
    
    result = await db.execute(
        delete(JobRecord).where(
            JobRecord.created_at < cutoff_date,
            JobRecord.status == "complete"  # Only delete completed jobs
        )
    )
    await db.commit()
    
    return {
        "message": f"Deleted {result.rowcount} jobs older than {days_old} days",
        "deleted_count": result.rowcount
    }

@app.post("/upload-agent-repo", dependencies=[Depends(verify_api_key)])
async def upload_agent_repo(
    file: UploadFile = File(...),
    entry_point: str = Form("agent.py"),
    db: AsyncSession = Depends(get_session)
):
    """Upload a ZIP archive containing a multi‑file agent repository."""
    if not file.filename.endswith(".zip"):
        raise HTTPException(400, "Only .zip files are allowed")

    # Enforce size limit
    file.file.seek(0, 2)
    size = file.file.tell()
    if size > MAX_ZIP_SIZE:
        raise HTTPException(413, f"File too large (max {MAX_ZIP_SIZE//1024//1024} MB)")
    await file.seek(0)

    repo_id = str(uuid.uuid4())
    extract_path = os.path.join(AGENT_REPO_DIR, repo_id)
    os.makedirs(extract_path, exist_ok=True)

    # Save uploaded zip temporarily
    temp_zip = os.path.join(tempfile.gettempdir(), f"{repo_id}.zip")
    with open(temp_zip, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Extract safely
    try:
        with zipfile.ZipFile(temp_zip, 'r') as zf:
            # Security: reject path traversal
            for member in zf.namelist():
                if member.startswith('/') or '..' in member:
                    raise HTTPException(400, f"Invalid file name: {member}")
            zf.extractall(extract_path)
    except zipfile.BadZipFile:
        raise HTTPException(400, "Invalid ZIP file")
    finally:
        os.remove(temp_zip)

    # Verify that entry_point exists inside extracted repo
    entry_full = os.path.join(extract_path, entry_point)
    if not os.path.isfile(entry_full):
        shutil.rmtree(extract_path, ignore_errors=True)
        raise HTTPException(400, f"Entry point '{entry_point}' not found in ZIP")

    # Optional: install requirements.txt if present
    req_file = os.path.join(extract_path, "requirements.txt")
    if os.path.exists(req_file):
        import subprocess
        # Run pip install with timeout; consider virtual env in production
        subprocess.run(
            ["pip", "install", "-r", "requirements.txt"],
            cwd=extract_path,
            capture_output=True,
            timeout=60,
            check=False
        )

    # Store in database
    repo_record = AgentRepo(
        id=repo_id,
        extract_path=extract_path,
        entry_point=entry_point,
        size_bytes=size,
        expires_at=datetime.utcnow() + timedelta(days=7)   # auto-expire after 7 days
    )
    db.add(repo_record)
    await db.commit()

    return {"repo_id": repo_id, "entry_point": entry_point}

@app.get("/metrics", dependencies=[Depends(verify_api_key)])
async def get_metrics(db: AsyncSession = Depends(get_session)):
    """Aggregate metrics across all completed jobs for the dashboard."""
    result = await db.execute(
        select(JobRecord).where(JobRecord.status == "complete").order_by(JobRecord.created_at.desc()).limit(100)
    )
    records = result.scalars().all()

    metrics = []
    for r in records:
        data = r.data or {}
        metrics.append({
            "job_id": r.id,
            "agent_path": r.agent_path,
            "pass_rate": r.pass_rate,
            "avg_latency_ms": r.avg_latency_ms,
            "n_runs": r.n_runs,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "bottlenecks": data.get("bottlenecks", []),
            "failure_clusters": data.get("failure_clusters", []),
        })
    return metrics


@app.get("/health")
async def health():
    return {"status": "ok", "service": "autoevalg-api"}


# ── WebSocket ─────────────────────────────────────────────────────────────────

class WSManager:
    def __init__(self):
        self.connections: dict[str, list[WebSocket]] = {}

    async def connect(self, job_id: str, ws: WebSocket):
        await ws.accept()
        self.connections.setdefault(job_id, []).append(ws)

    def disconnect(self, job_id: str, ws: WebSocket):
        if job_id in self.connections:
            self.connections[job_id].discard(ws) if hasattr(self.connections[job_id], 'discard') else None
            try:
                self.connections[job_id].remove(ws)
            except ValueError:
                pass

    async def broadcast(self, job_id: str, message: dict):
        for ws in list(self.connections.get(job_id, [])):
            try:
                await ws.send_json(message)
            except Exception:
                self.disconnect(job_id, ws)


ws_manager = WSManager()


@app.websocket("/ws/{job_id}")
async def websocket_endpoint(job_id: str, ws: WebSocket):
    await ws_manager.connect(job_id, ws)

    # Subscribe to Redis pub/sub channel for this job
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"ws:{job_id}")

    try:
        async def relay_redis():
            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        data = json.loads(message["data"])
                        await ws_manager.broadcast(job_id, data)
                    except Exception:
                        pass

        relay_task = asyncio.create_task(relay_redis())

        # Keep connection alive, handle client pings
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                await ws.send_json({"type": "ping"})

    except WebSocketDisconnect:
        pass
    finally:
        relay_task.cancel()
        await pubsub.unsubscribe(f"ws:{job_id}")
        ws_manager.disconnect(job_id, ws)