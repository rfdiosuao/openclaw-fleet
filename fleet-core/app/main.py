"""
OpenClaw Fleet Core - 主应用
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from typing import List
import asyncio

from app.config import settings
from app.services.database import init_db
from app.services.redis_client import redis_client
from app.api.routes import instances, tasks, memory, subtasks

# WebSocket连接管理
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
    # 启动
    await init_db()
    print("Database initialized")

    # 启动心跳检查任务
    asyncio.create_task(check_stale_instances())

    yield

    # 关闭
    await redis_client.close()


app = FastAPI(
    title="OpenClaw Fleet Manager",
    description="多实例协同系统协调中心API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(instances.router)
app.include_router(tasks.router)
app.include_router(memory.router)
app.include_router(subtasks.router)


# WebSocket端点
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket实时推送
    用于Dashboard实时更新
    """
    await manager.connect(websocket)
    try:
        while True:
            # 保持连接，等待消息
            data = await websocket.receive_text()
            # 可以处理客户端发来的消息
    except WebSocketDisconnect:
        manager.disconnect(websocket)


@app.get("/api/dashboard")
async def get_dashboard():
    """获取Dashboard数据"""
    from app.services.database import async_session
    from app.models.database import Instance, Task, Memory
    from sqlalchemy import select, func

    async with async_session() as db:
        # 获取实例统计
        result = await db.execute(select(Instance))
        instances = result.scalars().all()

        online_count = sum(1 for i in instances if i.status == "online")
        offline_count = sum(1 for i in instances if i.status == "offline")
        busy_count = sum(1 for i in instances if i.status == "busy")

        # 获取最近任务
        result = await db.execute(
            select(Task).order_by(Task.created_at.desc()).limit(10)
        )
        recent_tasks = result.scalars().all()

        # 获取记忆统计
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
                    "capabilities": i.capabilities,
                    "last_heartbeat": i.last_heartbeat.isoformat() if i.last_heartbeat else None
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
    """健康检查"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


async def check_stale_instances():
    """后台任务：检查离线实例"""
    from app.services.database import async_session
    from app.models.database import Instance
    from sqlalchemy import select, update
    from datetime import datetime, timedelta

    while True:
        await asyncio.sleep(30)  # 每30秒检查一次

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
                        # 标记离线
                        instance.status = "offline"
                        # TODO: 转移进行中的任务
                        await manager.broadcast({
                            "type": "instance_offline",
                            "instance_id": instance.id
                        })

            await db.commit()