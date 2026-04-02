"""
WebSocket 连接管理器
用于实时任务推送
"""
from fastapi import WebSocket
from typing import Dict


class InstanceConnectionManager:
    """每个实例单独的 WebSocket 连接，用于实时推送任务"""
    def __init__(self):
        self.instance_connections: Dict[str, WebSocket] = {}

    async def connect_instance(self, instance_id: str, websocket: WebSocket):
        await websocket.accept()
        self.instance_connections[instance_id] = websocket
        print(f"[WS] Instance {instance_id} connected")

    def disconnect_instance(self, instance_id: str):
        self.instance_connections.pop(instance_id, None)
        print(f"[WS] Instance {instance_id} disconnected")

    async def send_to_instance(self, instance_id: str, message: dict):
        """向指定实例推送消息"""
        if instance_id in self.instance_connections:
            try:
                await self.instance_connections[instance_id].send_json(message)
                msg_type = message.get("type", "unknown")
                print(f"[WS] Sent to {instance_id}: {msg_type}")
                return True
            except Exception as e:
                print(f"[WS] Failed to send to {instance_id}: {e}")
                self.disconnect_instance(instance_id)
                return False
        return False

    async def broadcast_to_instances(self, message: dict):
        """广播给所有连接的实例"""
        for instance_id in list(self.instance_connections.keys()):
            await self.send_to_instance(instance_id, message)


# 全局单例
ws_manager = InstanceConnectionManager()
