"""
API Pydantic模型
"""
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field


# ============ 实例相关 ============

class InstanceSelfRegister(BaseModel):
    """实例自注册请求（无需预分配Token）"""
    id: Optional[str] = None  # 不提供则自动生成
    name: Optional[str] = None
    capabilities: List[str] = []
    capacity: int = 1
    tags: List[str] = []
    # 身份信息
    owner: Optional[str] = None        # 负责人: "张三"
    environment: Optional[str] = None  # 环境: dev/staging/prod
    project: Optional[str] = None      # 项目名称
    description: Optional[str] = None  # 描述信息
    location: Optional[str] = None     # 位置: "北京/阿里云"


class InstanceRegister(BaseModel):
    """实例注册请求"""
    id: str
    token: str
    name: Optional[str] = None
    capabilities: List[str] = []
    capacity: int = 1
    tags: List[str] = []
    # 身份信息
    owner: Optional[str] = None
    environment: Optional[str] = None
    project: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None


class InstanceHeartbeat(BaseModel):
    """心跳请求"""
    instance_id: str
    instance_token: str
    status: str = "online"
    load: int = 0


class InstanceResponse(BaseModel):
    """实例响应"""
    id: str
    name: Optional[str]
    status: str
    capabilities: List[str]
    capacity: int
    current_load: int
    last_heartbeat: Optional[datetime]
    # 身份信息
    owner: Optional[str] = None
    environment: Optional[str] = None
    project: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    tags: List[str] = []

    class Config:
        from_attributes = True


# ============ 任务相关 ============

class TaskSubmit(BaseModel):
    """任务提交请求"""
    type: str
    payload: dict = {}
    strategy: str = "parallel"  # parallel, sequential, broadcast
    user_token: Optional[str] = None
    target_instances: Optional[List[str]] = None
    max_duration: Optional[int] = None  # PUA循环用


class TaskResponse(BaseModel):
    """任务响应"""
    id: str
    type: str
    status: str
    strategy: str
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    result: Optional[dict]

    class Config:
        from_attributes = True


class SubtaskResponse(BaseModel):
    """子任务响应"""
    id: str
    task_id: str
    instance_id: Optional[str]
    status: str
    result: Optional[dict]

    class Config:
        from_attributes = True


# ============ 记忆相关 ============

class MemorySave(BaseModel):
    """记忆保存请求"""
    instance_id: str
    instance_token: str
    task_id: Optional[str] = None
    memory_type: str  # decision, finding, context, code_pattern
    content: str
    tags: List[str] = []
    embedding: Optional[List[float]] = None  # 可选：预计算的向量


class MemoryQuery(BaseModel):
    """记忆查询请求"""
    query: str
    scope: str = "global"  # local, global, all
    tags: Optional[List[str]] = None
    instance_filter: Optional[List[str]] = None
    limit: int = 20


class VectorSearchRequest(BaseModel):
    """向量搜索请求"""
    embedding: List[float]  # 查询向量
    memory_type: Optional[str] = None
    tags: Optional[List[str]] = None
    limit: int = 10


class MemoryResponse(BaseModel):
    """记忆响应"""
    id: int
    instance_id: Optional[str]
    task_id: Optional[str]
    memory_type: str
    content: str
    tags: List[str]
    similarity: Optional[float] = None  # 向量搜索时返回
    created_at: datetime

    class Config:
        from_attributes = True


# ============ PUA循环 ============

class PUALoopTask(BaseModel):
    """PUA循环任务"""
    type: str = "pua_loop"
    base_task: TaskSubmit
    max_duration: int = 30  # 分钟
    no_improvement_threshold: int = 3
    improvement_threshold: float = 0.05


class PUALoopProgress(BaseModel):
    """PUA循环进度"""
    task_id: str
    iteration: int
    elapsed_time: int  # 秒
    max_duration: int  # 分钟
    improvement: float
    current_best: Optional[str]
    last_critique: Optional[str]


# ============ 通用响应 ============

class SuccessResponse(BaseModel):
    """成功响应"""
    status: str = "success"
    message: Optional[str] = None


class ErrorResponse(BaseModel):
    """错误响应"""
    status: str = "error"
    error: str
    detail: Optional[str] = None


class DashboardData(BaseModel):
    """Dashboard数据"""
    instances: List[InstanceResponse]
    tasks: List[TaskResponse]
    memory_stats: dict
    online_count: int
    offline_count: int
    busy_count: int