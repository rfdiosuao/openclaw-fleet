"""
Redis客户端服务
"""
import redis.asyncio as redis
from app.config import settings

redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)


async def get_redis():
    """获取Redis客户端"""
    return redis_client