"""
OpenClaw Fleet Core - 主应用
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from datetime import datetime
from typing import List
import asyncio
import time
from collections import defaultdict

from app.config import settings
from app.services.database import init_db
from app.services.redis_client import redis_client
from app.services.websocket_manager import ws_manager
from app.api.routes import instances, tasks, memory, subtasks, memos, pua

# Metrics storage
metrics_data = defaultdict(lambda: {"count": 0, "total_time": 0, "errors": 0})
request_counter = defaultdict(int)
start_time = time.time()

# Dashboard WebSocket 连接管理
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    await init_db()
    print("Database initialized")
    asyncio.create_task(check_stale_instances())
    yield
    await redis_client.close()


app = FastAPI(
    title="OpenClaw Fleet Manager",
    description="多实例协同系统协调中心API",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(instances.router)
app.include_router(tasks.router)
app.include_router(memory.router)
app.include_router(subtasks.router)
app.include_router(memos.router)
app.include_router(pua.router)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.websocket("/ws/instance/{instance_id}")
async def instance_websocket_endpoint(websocket: WebSocket, instance_id: str):
    await ws_manager.connect_instance(instance_id, websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping" or (data.startswith("{") and '"type":"ping"' in data):
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        ws_manager.disconnect_instance(instance_id)
    except Exception as e:
        print(f"[WS] Instance {instance_id} error: {e}")
        ws_manager.disconnect_instance(instance_id)


@app.get("/api/dashboard")
async def get_dashboard():
    from app.services.database import async_session
    from app.models.database import Instance, Task, Memory
    from sqlalchemy import select, func

    async with async_session() as db:
        result = await db.execute(select(Instance))
        instances = result.scalars().all()

        online_count = sum(1 for i in instances if i.status == "online")
        offline_count = sum(1 for i in instances if i.status == "offline")
        busy_count = sum(1 for i in instances if i.status == "busy")

        result = await db.execute(
            select(Task).order_by(Task.created_at.desc()).limit(10)
        )
        recent_tasks = result.scalars().all()

        result = await db.execute(select(func.count(Memory.id)))
        memory_count = result.scalar()

        return {
            "instances": [
                {
                    "id": i.id,
                    "name": i.name,
                    "status": i.status,
                    "load": i.current_load,
                    "capacity": i.capacity,
                    "capabilities": i.capabilities or [],
                    "last_heartbeat": i.last_heartbeat.isoformat() if i.last_heartbeat else None,
                    "tags": i.tags or []
                }
                for i in instances
            ],
            "recent_tasks": [
                {
                    "id": t.id,
                    "type": t.type,
                    "status": t.status,
                    "created_at": t.created_at.isoformat()
                }
                for t in recent_tasks
            ],
            "stats": {
                "online_count": online_count,
                "offline_count": offline_count,
                "busy_count": busy_count,
                "memory_count": memory_count
            }
        }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics():
    from app.services.database import async_session
    from app.models.database import Instance, Task, Memory
    from sqlalchemy import select, func

    async with async_session() as db:
        result = await db.execute(select(Instance))
        instances = result.scalars().all()

        online = sum(1 for i in instances if i.status == "online")
        offline = sum(1 for i in instances if i.status == "offline")
        busy = sum(1 for i in instances if i.status == "busy")
        total_load = sum(i.current_load or 0 for i in instances)
        total_capacity = sum(i.capacity or 1 for i in instances)

        result = await db.execute(
            select(Task.status, func.count(Task.id)).group_by(Task.status)
        )
        task_counts = dict(result.all())

        result = await db.execute(select(func.count(Memory.id)))
        memory_count = result.scalar() or 0

        result = await db.execute(
            select(Memory.memory_type, func.count(Memory.id)).group_by(Memory.memory_type)
        )
        memory_by_type = dict(result.all())

    uptime = time.time() - start_time

    metrics = f"""# HELP fleet_uptime_seconds Fleet Core 运行时间
# TYPE fleet_uptime_seconds counter
fleet_uptime_seconds {uptime:.2f}

# HELP fleet_instances_total 实例总数
# TYPE fleet_instances_total gauge
fleet_instances_total {len(instances)}

# HELP fleet_instances_online 在线实例数
# TYPE fleet_instances_online gauge
fleet_instances_online {online}

# HELP fleet_instances_offline 离线实例数
# TYPE fleet_instances_offline gauge
fleet_instances_offline {offline}

# HELP fleet_instances_busy 忙碌实例数
# TYPE fleet_instances_busy gauge
fleet_instances_busy {busy}

# HELP fleet_load_current 当前总负载
# TYPE fleet_load_current gauge
fleet_load_current {total_load}

# HELP fleet_capacity_total 总容量
# TYPE fleet_capacity_total gauge
fleet_capacity_total {total_capacity}

# HELP fleet_tasks_pending 待处理任务数
# TYPE fleet_tasks_pending gauge
fleet_tasks_pending {task_counts.get("pending", 0)}

# HELP fleet_tasks_running 运行中任务数
# TYPE fleet_tasks_running gauge
fleet_tasks_running {task_counts.get("running", 0)}

# HELP fleet_tasks_completed 已完成任务数
# TYPE fleet_tasks_completed gauge
fleet_tasks_completed {task_counts.get("completed", 0)}

# HELP fleet_tasks_failed 失败任务数
# TYPE fleet_tasks_failed gauge
fleet_tasks_failed {task_counts.get("failed", 0)}

# HELP fleet_memory_total 记忆条目总数
# TYPE fleet_memory_total gauge
fleet_memory_total {memory_count}
"""
    return metrics


async def check_stale_instances():
    from app.services.database import async_session
    from app.models.database import Instance
    from sqlalchemy import select
    from datetime import datetime, timedelta

    while True:
        await asyncio.sleep(30)

        async with async_session() as db:
            result = await db.execute(
                select(Instance).where(Instance.status != "offline")
            )
            instances = result.scalars().all()

            now = datetime.utcnow()
            timeout = timedelta(seconds=settings.HEARTBEAT_TIMEOUT)

            for instance in instances:
                if instance.last_heartbeat:
                    elapsed = now - instance.last_heartbeat
                    if elapsed > timeout:
                        instance.status = "offline"
                        await manager.broadcast({
                            "type": "instance_offline",
                            "instance_id": instance.id
                        })

            await db.commit()
