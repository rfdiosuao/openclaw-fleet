"""
实例管理路由
"""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
from typing import List
import hashlib
import secrets
import uuid

from app.models.schemas import (
    InstanceRegister, InstanceHeartbeat, InstanceResponse, SuccessResponse,
    InstanceSelfRegister
)
from app.config import settings
from app.services.database import get_db, async_session
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.models.database import Instance, InstanceToken
from app.services.redis_client import redis_client
from app.services.auth import verify_instance_token, create_session_token

router = APIRouter(prefix="/api/instance", tags=["instance"])


def generate_token():
    """生成实例Token"""
    return "fleet_" + secrets.token_hex(16)


@router.post("/self_register")
async def self_register_instance(
    data: InstanceSelfRegister,
    db: AsyncSession = Depends(get_db)
):
    """
    实例自注册（无需预分配Token）
    1. 自动生成 instance_id（如未提供）
    2. 生成 Token 并存储
    3. 创建实例记录
    4. 返回 Token 供实例保存

    适用场景：开发测试、内部网络
    """
    # 生成或使用提供的 instance_id
    instance_id = data.id or f"auto-{uuid.uuid4().hex[:12]}"

    # 检查是否已存在
    result = await db.execute(
        select(Instance).where(Instance.id == instance_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        # 已存在，返回错误（不能重复自注册）
        raise HTTPException(
            status_code=409,
            detail=f"Instance {instance_id} already exists. Use /register with your saved token."
        )

    # 生成 Token
    token = generate_token()
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session_token = create_session_token(instance_id)

    # 存储到 instance_tokens 表
    stored_token = InstanceToken(
        instance_id=instance_id,
        token_hash=token_hash,
        description=f"Self-registered: {data.name or 'Auto-generated'}"
    )
    db.add(stored_token)

    # 创建实例记录
    instance = Instance(
        id=instance_id,
        name=data.name or instance_id,
        token_hash=token_hash,
        session_token=session_token,
        capabilities=data.capabilities,
        capacity=data.capacity,
        tags=data.tags,
        status="online",
        last_heartbeat=datetime.utcnow(),
        # 身份信息
        owner=data.owner,
        environment=data.environment,
        project=data.project,
        description=data.description,
        location=data.location
    )
    db.add(instance)

    await db.commit()

    # 更新Redis缓存
    await redis_client.hset(
        f"instance:{instance_id}",
        mapping={
            "status": "online",
            "last_heartbeat": datetime.utcnow().isoformat(),
            "load": "0"
        }
    )

    return {
        "status": "registered",
        "instance_id": instance_id,
        "token": token,  # 返回原始Token，实例需要保存
        "session_token": session_token,
        "message": "Save the token! You'll need it for heartbeat and reconnect."
    }


@router.post("/register")
async def register_instance(
    data: InstanceRegister,
    db: AsyncSession = Depends(get_db)
):
    """
    实例注册
    1. 验证预分配的Token
    2. 创建或更新实例记录
    3. 返回会话Token
    """
    # 验证Token
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()

    # 检查预分配Token表
    result = await db.execute(
        select(InstanceToken).where(InstanceToken.instance_id == data.id)
    )
    stored_token = result.scalar_one_or_none()

    if not stored_token:
        raise HTTPException(status_code=401, detail="Instance ID not registered")

    if stored_token.token_hash != token_hash:
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 创建或更新实例
    result = await db.execute(
        select(Instance).where(Instance.id == data.id)
    )
    instance = result.scalar_one_or_none()

    session_token = create_session_token(data.id)

    if instance:
        # 更新现有实例
        instance.name = data.name or instance.name
        instance.capabilities = data.capabilities
        instance.capacity = data.capacity
        instance.tags = data.tags
        instance.status = "online"
        instance.last_heartbeat = datetime.utcnow()
        instance.session_token = session_token
        # 更新身份信息
        if data.owner:
            instance.owner = data.owner
        if data.environment:
            instance.environment = data.environment
        if data.project:
            instance.project = data.project
        if data.description:
            instance.description = data.description
        if data.location:
            instance.location = data.location
    else:
        # 创建新实例
        instance = Instance(
            id=data.id,
            name=data.name or data.id,
            token_hash=token_hash,
            session_token=session_token,
            capabilities=data.capabilities,
            capacity=data.capacity,
            tags=data.tags,
            status="online",
            last_heartbeat=datetime.utcnow(),
            # 身份信息
            owner=data.owner,
            environment=data.environment,
            project=data.project,
            description=data.description,
            location=data.location
        )
        db.add(instance)

    await db.commit()

    # 更新Redis缓存
    await redis_client.hset(
        f"instance:{data.id}",
        mapping={
            "status": "online",
            "last_heartbeat": datetime.utcnow().isoformat(),
            "load": "0"
        }
    )

    return {
        "status": "registered",
        "instance_id": data.id,
        "session_token": session_token
    }


@router.post("/heartbeat")
async def heartbeat(
    data: InstanceHeartbeat,
    db: AsyncSession = Depends(get_db)
):
    """
    心跳上报
    """
    # 验证实例Token
    if not await verify_instance_token(data.instance_id, data.instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    now = datetime.utcnow()

    # 更新数据库
    await db.execute(
        update(Instance)
        .where(Instance.id == data.instance_id)
        .values(
            status=data.status,
            current_load=data.load,
            last_heartbeat=now
        )
    )
    await db.commit()

    # 更新Redis缓存（快速读取）
    await redis_client.hset(
        f"instance:{data.instance_id}",
        mapping={
            "status": data.status,
            "last_heartbeat": now.isoformat(),
            "load": str(data.load)
        }
    )

    return {"status": "acknowledged"}


@router.get("/list")
async def list_instances(
    db: AsyncSession = Depends(get_db)
) -> List[InstanceResponse]:
    """获取所有实例列表"""
    result = await db.execute(select(Instance))
    instances = result.scalars().all()
    return [InstanceResponse.model_validate(i) for i in instances]


@router.get("/{instance_id}")
async def get_instance(
    instance_id: str,
    db: AsyncSession = Depends(get_db)
) -> InstanceResponse:
    """获取单个实例详情"""
    result = await db.execute(
        select(Instance).where(Instance.id == instance_id)
    )
    instance = result.scalar_one_or_none()

    if not instance:
        raise HTTPException(status_code=404, detail="Instance not found")

    return InstanceResponse.model_validate(instance)


@router.post("/unregister")
async def unregister_instance(
    data: InstanceHeartbeat,
    db: AsyncSession = Depends(get_db)
):
    """
    实例注销
    将实例标记为离线
    """
    # 验证实例Token
    if not await verify_instance_token(data.instance_id, data.instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 更新状态为离线
    await db.execute(
        update(Instance)
        .where(Instance.id == data.instance_id)
        .values(status="offline", last_heartbeat=datetime.utcnow())
    )
    await db.commit()

    # 清除Redis缓存
    await redis_client.hset(
        f"instance:{data.instance_id}",
        mapping={
            "status": "offline",
            "last_heartbeat": datetime.utcnow().isoformat(),
            "load": "0"
        }
    )

    return {"status": "unregistered", "instance_id": data.instance_id}