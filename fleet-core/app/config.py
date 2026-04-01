"""
OpenClaw Fleet Core - 协调中心API
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """应用配置"""
    # 数据库
    DATABASE_URL: str = "postgresql+asyncpg://openclaw:openclaw123@localhost:5432/fleet"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # 安全
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24小时

    # 实例认证
    INSTANCE_TOKEN_SECRET: str = "instance-token-secret-change-in-production"

    # 心跳
    HEARTBEAT_INTERVAL: int = 30  # 秒
    HEARTBEAT_TIMEOUT: int = 90   # 秒，超过此时间标记离线

    # 任务
    MAX_TASK_RETRIES: int = 3
    TASK_TIMEOUT: int = 3600  # 秒

    # CORS
    CORS_ORIGINS: str = "*"

    class Config:
        env_file = ".env"


settings = Settings()