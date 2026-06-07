from sqlalchemy import Column, String, DateTime, Text, BigInteger, Integer, JSON, Float
from sqlalchemy.sql import func
from db.database import Base
from datetime import datetime

class AgentRepo(Base):
    __tablename__ = "agent_repos"
    id = Column(String(36), primary_key=True)
    extract_path = Column(String(512), nullable=False)
    entry_point = Column(String(256), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True), nullable=True)
    size_bytes = Column(BigInteger, nullable=True)

class JobRecord(Base):
    __tablename__ = "jobs"
    id = Column(String, primary_key=True)
    agent_path = Column(String)
    n_runs = Column(Integer, default=5)
    status = Column(String, default="pending")
    data = Column(JSON, default=dict)
    pass_rate = Column(Float, default=0.0)
    avg_latency_ms = Column(Float, default=0.0)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)