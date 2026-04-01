"""
OpenClaw Fleet Connector Plugin
用于 OpenClaw 实例连接到 Fleet Core 协调中心
"""
import asyncio
import httpx
import hashlib
from datetime import datetime
from typing import Optional, Dict, List, Any, Callable
import json


class FleetConnector:
    """Fleet Core 连接器"""

    def __init__(
        self,
        instance_id: str,
        instance_token: str,
        fleet_url: str = "http://localhost:8000",
        name: Optional[str] = None,
        capabilities: List[str] = [],
        capacity: int = 1
    ):
        """
        初始化连接器

        Args:
            instance_id: 实例ID（需预先在Fleet Core注册）
            instance_token: 实例Token（用于认证）
            fleet_url: Fleet Core API地址
            name: 实例名称
            capabilities: 能力列表，如 ["code_review", "architecture", "bug_fix"]
            capacity: 并发任务容量
        """
        self.instance_id = instance_id
        self.instance_token = instance_token
        self.fleet_url = fleet_url
        self.name = name
        self.capabilities = capabilities
        self.capacity = capacity

        self.session_token: Optional[str] = None
        self.current_load = 0
        self.status = "offline"

        self.http_client = httpx.AsyncClient(timeout=30.0)

        # 任务处理器注册
        self.task_handlers: Dict[str, Callable] = {}

        # 运行状态
        self._running = False
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._poll_task: Optional[asyncio.Task] = None

    def register_handler(self, task_type: str, handler: Callable):
        """注册任务处理器"""
        self.task_handlers[task_type] = handler

    async def connect(self) -> bool:
        """
        连接到 Fleet Core
        返回是否成功
        """
        try:
            response = await self.http_client.post(
                f"{self.fleet_url}/api/instance/register",
                json={
                    "id": self.instance_id,
                    "token": self.instance_token,
                    "name": self.name,
                    "capabilities": self.capabilities,
                    "capacity": self.capacity,
                    "tags": []
                }
            )

            if response.status_code == 200:
                data = response.json()
                self.session_token = data.get("session_token")
                self.status = "online"
                return True
            else:
                print(f"Registration failed: {response.text}")
                return False

        except Exception as e:
            print(f"Connection error: {e}")
            return False

    async def heartbeat(self) -> bool:
        """发送心跳"""
        if not self.session_token:
            return False

        try:
            response = await self.http_client.post(
                f"{self.fleet_url}/api/instance/heartbeat",
                json={
                    "instance_id": self.instance_id,
                    "instance_token": self.instance_token,
                    "status": self.status,
                    "load": self.current_load
                }
            )
            return response.status_code == 200
        except Exception as e:
            print(f"Heartbeat error: {e}")
            return False

    async def start(self):
        """启动连接器（心跳+任务轮询）"""
        if await self.connect():
            self._running = True
            # 启动心跳任务
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            # 启动任务轮询
            self._poll_task = asyncio.create_task(self._poll_tasks())
            print(f"Connector started: {self.instance_id}")
        else:
            raise Exception("Failed to connect to Fleet Core")

    async def stop(self):
        """停止连接器"""
        self._running = False
        self.status = "offline"
        await self.heartbeat()  # 发送最后一次心跳

        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        if self._poll_task:
            self._poll_task.cancel()

        await self.http_client.aclose()

    async def _heartbeat_loop(self):
        """心跳循环"""
        while self._running:
            await self.heartbeat()
            await asyncio.sleep(30)  # 每30秒心跳

    async def _poll_tasks(self):
        """任务轮询（简化版，实际应通过WebSocket接收）"""
        # TODO: 实现WebSocket长连接接收任务
        # 当前使用简单的HTTP轮询
        while self._running:
            try:
                # 检查是否有分配给自己的任务
                # 这需要 Fleet Core 提供任务查询接口
                await asyncio.sleep(5)
            except Exception as e:
                print(f"Poll error: {e}")

    async def report_task_status(
        self,
        task_id: str,
        subtask_id: str,
        status: str,
        result: Optional[Dict] = None,
        error: Optional[str] = None
    ):
        """上报任务状态"""
        try:
            response = await self.http_client.post(
                f"{self.fleet_url}/api/subtask/report",
                json={
                    "subtask_id": subtask_id,
                    "instance_id": self.instance_id,
                    "instance_token": self.instance_token,
                    "status": status,
                    "result": result,
                    "error": error
                }
            )
            return response.status_code == 200
        except Exception as e:
            print(f"Report error: {e}")
            return False

    async def save_memory(
        self,
        task_id: str,
        memory_type: str,
        content: str,
        tags: List[str] = []
    ):
        """保存记忆到全局库"""
        try:
            response = await self.http_client.post(
                f"{self.fleet_url}/api/memory/save",
                json={
                    "instance_id": self.instance_id,
                    "instance_token": self.instance_token,
                    "task_id": task_id,
                    "memory_type": memory_type,
                    "content": content,
                    "tags": tags
                }
            )
            return response.json() if response.status_code == 200 else None
        except Exception as e:
            print(f"Memory save error: {e}")
            return None

    async def search_memory(
        self,
        query: str,
        tags: Optional[List[str]] = None,
        memory_type: Optional[str] = None,
        limit: int = 20
    ):
        """搜索全局记忆"""
        try:
            params = {"query": query, "limit": limit}
            if tags:
                params["tags"] = ",".join(tags)
            if memory_type:
                params["memory_type"] = memory_type

            response = await self.http_client.get(
                f"{self.fleet_url}/api/memory/search",
                params=params
            )
            return response.json() if response.status_code == 200 else []
        except Exception as e:
            print(f"Memory search error: {e}")
            return []

    async def execute_task(self, task_type: str, payload: Dict) -> Dict:
        """执行任务（调用注册的处理器）"""
        handler = self.task_handlers.get(task_type)
        if not handler:
            return {"error": f"No handler for task type: {task_type}"}

        self.current_load += 1
        self.status = "busy"
        await self.heartbeat()

        try:
            result = await handler(payload)
            return {"result": result}
        except Exception as e:
            return {"error": str(e)}
        finally:
            self.current_load -= 1
            self.status = "online" if self.current_load < self.capacity else "busy"
            await self.heartbeat()


# 示例使用
async def example_handler(payload: Dict) -> Dict:
    """示例任务处理器"""
    # 这里实现实际的任务逻辑
    await asyncio.sleep(1)  # 模拟处理
    return {"processed": True, "input": payload}


async def main():
    connector = FleetConnector(
        instance_id="openclaw-dev-01",
        instance_token="oc_xxxxxxxxxxxxx",  # 需要预分配的Token
        fleet_url="http://160.202.254.29:8000",
        name="OpenClaw Dev Instance",
        capabilities=["code_review", "bug_fix", "architecture"],
        capacity=5
    )

    # 注册处理器
    connector.register_handler("code_review", example_handler)
    connector.register_handler("bug_fix", example_handler)

    try:
        await connector.start()
        # 保持运行
        while True:
            await asyncio.sleep(60)
    except KeyboardInterrupt:
        await connector.stop()


if __name__ == "__main__":
    asyncio.run(main())