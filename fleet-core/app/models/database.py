"""
数据库模型
"""
from datetime import datetime
from typing import Optional, List
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, ForeignKey, Enum
from sqlalchemy.orm import relationship, DeclarativeBase
from sqlalchemy.sql import func
import enum
import uuid

# 向量支持
try:
    from pgvector.sqlalchemy import Vector
    HAS_PGVECTOR = True
except ImportError:
    HAS_PGVECTOR = False
    Vector = lambda dim: Text  # fallback


class Base(DeclarativeBase):
    pass


class InstanceStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"
    ERROR = "error"


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    DISPATCHED = "dispatched"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CANCELLING = "cancelling"
    TRANSFERRING = "transferring"


class Instance(Base):
    """实例表"""
    __tablename__ = "instances"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=True)
    token_hash = Column(String(128), nullable=False)  # 存储token的hash
    session_token = Column(String(256), nullable=True)
    url = Column(String(256), nullable=True)
    capacity = Column(Integer, default=1)
    capabilities = Column(JSON, default=list)  # ["code_review", "architecture", ...]
    tags = Column(JSON, default=list)
    status = Column(String(32), default="offline")
    current_load = Column(Integer, default=0)
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    # 身份信息字段
    owner = Column(String(128), nullable=True)        # 负责人: "张三"
    environment = Column(String(32), nullable=True)   # 环境: dev/staging/prod
    project = Column(String(128), nullable=True)      # 项目: "openclaw-fleet"
    description = Column(Text, nullable=True)         # 描述: "开发环境主实例"
    location = Column(String(64), nullable=True)      # 位置: "北京/阿里云"

    # 关系
    subtasks = relationship("Subtask", back_populates="instance")
    memories = relationship("Memory", back_populates="instance")


class Task(Base):
    """任务表"""
    __tablename__ = "tasks"

    id = Column(String(64), primary_key=True)
    type = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=True)
    strategy = Column(String(32), default="parallel")  # parallel, sequential, broadcast
    status = Column(String(32), default="pending")
    user_id = Column(String(64), nullable=True)
    retry_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    result = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=func.now())
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # 关系
    subtasks = relationship("Subtask", back_populates="task")


class Subtask(Base):
    """子任务表"""
    __tablename__ = "subtasks"

    id = Column(String(64), primary_key=True)
    task_id = Column(String(64), ForeignKey("tasks.id"), nullable=False)
    instance_id = Column(String(64), ForeignKey("instances.id"), nullable=True)
    payload = Column(JSON, nullable=True)
    status = Column(String(32), default="pending")
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now())
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # 关系
    task = relationship("Task", back_populates="subtasks")
    instance = relationship("Instance", back_populates="subtasks")


class Memory(Base):
    """共享记忆表"""
    __tablename__ = "memories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    instance_id = Column(String(64), ForeignKey("instances.id"), nullable=True)
    task_id = Column(String(64), nullable=True)
    memory_type = Column(String(32), nullable=False)  # decision, finding, context, code_pattern
    content = Column(Text, nullable=False)
    tags = Column(JSON, default=list)
    # 向量嵌入 (OpenAI ada-002 维度)
    embedding = Column(Vector(1536), nullable=True) if HAS_PGVECTOR else Column(Text, nullable=True)
    created_at = Column(DateTime, default=func.now())

    # 关系
    instance = relationship("Instance", back_populates="memories")


class InstanceToken(Base):
    """实例Token表（预分配）"""
    __tablename__ = "instance_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    instance_id = Column(String(64), unique=True, nullable=False)
    token_hash = Column(String(128), nullable=False)
    description = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=func.now())


class HeartbeatLog(Base):
    """心跳日志（可选，用于监控）"""
    __tablename__ = "heartbeat_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    instance_id = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    load = Column(Integer, default=0)
    timestamp = Column(DateTime, default=func.now())