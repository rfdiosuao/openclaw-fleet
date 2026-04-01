"""
认证服务
"""
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import select
import hashlib
import secrets
from jose import JWTError, jwt

from app.config import settings


def hash_token(token: str) -> str:
    """哈希Token"""
    return hashlib.sha256(token.encode()).hexdigest()


def create_session_token(instance_id: str) -> str:
    """创建会话Token"""
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "instance_id": instance_id,
        "exp": expire,
        "type": "session"
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def verify_session_token(token: str) -> Optional[str]:
    """验证会话Token，返回instance_id"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("type") != "session":
            return None
        return payload.get("instance_id")
    except JWTError:
        return None


async def verify_instance_token(instance_id: str, token: str, db) -> bool:
    """
    验证实例Token
    """
    from app.models.database import Instance

    token_hash = hash_token(token)

    result = await db.execute(
        select(Instance).where(Instance.id == instance_id)
    )
    instance = result.scalar_one_or_none()

    if not instance:
        return False

    # 验证token hash
    return instance.token_hash == token_hash


def generate_instance_token() -> str:
    """生成新的实例Token"""
    return f"oc_{secrets.token_urlsafe(32)}"