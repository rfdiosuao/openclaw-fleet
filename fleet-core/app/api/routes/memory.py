"""
记忆管理路由
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List
from datetime import datetime

from app.models.schemas import MemorySave, MemoryQuery, MemoryResponse
from app.services.database import get_db
from app.models.database import Memory
from app.services.redis_client import redis_client
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.post("/save")
async def save_memory(
    data: MemorySave,
    db: AsyncSession = Depends(get_db)
):
    """
    保存记忆到全局库
    """
    memory = Memory(
        instance_id=data.instance_id,
        task_id=data.task_id,
        memory_type=data.memory_type,
        content=data.content,
        tags=data.tags
    )
    db.add(memory)
    await db.commit()

    # 更新Redis缓存（热点记忆）
    cache_key = f"memory:recent:{data.memory_type}"
    await redis_client.lpush(cache_key, memory.id)
    await redis_client.ltrim(cache_key, 0, 99)  # 保留最近100条

    return {"status": "saved", "memory_id": memory.id}


@router.get("/search")
async def search_memory(
    query: str,
    tags: str = None,
    memory_type: str = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    搜索记忆
    """
    # 构建查询
    stmt = select(Memory).order_by(Memory.created_at.desc()).limit(limit)

    if memory_type:
        stmt = stmt.where(Memory.memory_type == memory_type)

    # 执行查询
    result = await db.execute(stmt)
    memories = result.scalars().all()

    # TODO: 实现全文搜索和向量搜索
    # 当前仅返回最近记忆，后续可集成PostgreSQL FTS或向量数据库

    return [MemoryResponse.model_validate(m) for m in memories]


@router.get("/recent")
async def get_recent_memories(
    limit: int = 10,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """获取最近记忆"""
    result = await db.execute(
        select(Memory)
        .order_by(Memory.created_at.desc())
        .limit(limit)
    )
    memories = result.scalars().all()
    return [MemoryResponse.model_validate(m) for m in memories]