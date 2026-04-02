"""
Memos 插件集成路由

提供与 memos-local-openclaw-plugin 的集成接口
支持本地记忆同步到 Fleet Core 全局记忆库
"""
from fastapi import APIRouter, HTTPException, Depends, Header
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel

from app.services.database import get_db
from app.models.database import Memory, Instance
from app.services.redis_client import redis_client
from app.services.auth import verify_instance_token
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

router = APIRouter(prefix="/api/memos", tags=["memos"])


# ============ Memos 数据模型 ============

class MemosEntry(BaseModel):
    """Memos 记忆条目格式"""
    id: Optional[str] = None
    content: str
    tags: List[str] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    # 扩展字段
    memory_type: str = "context"  # decision, finding, context, code_pattern
    embedding: Optional[List[float]] = None


class MemosSyncRequest(BaseModel):
    """Memos 同步请求"""
    instance_id: str
    instance_token: str
    memos: List[MemosEntry]
    full_sync: bool = False  # 是否全量同步


class MemosSyncResponse(BaseModel):
    """Memos 同步响应"""
    status: str
    synced_count: int
    skipped_count: int
    errors: Optional[List[dict]] = None


# ============ 同步接口 ============

@router.post("/sync", response_model=MemosSyncResponse)
async def sync_memos(
    data: MemosSyncRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    从 memos-local-openclaw-plugin 同步记忆到 Fleet Core

    支持两种模式:
    - 增量同步: 只同步新/更新的记忆
    - 全量同步: 清空原有记忆，重新导入

    使用方式:
    1. 在 OpenClaw 配置 memos 插件
    2. 配置 fleet sync endpoint: https://fleet.heang.top/api/memos/sync
    3. 插件定期调用此接口同步记忆
    """
    # 验证实例
    if not await verify_instance_token(data.instance_id, data.instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    synced_count = 0
    skipped_count = 0
    errors = []

    # 全量同步: 先删除该实例的所有记忆
    if data.full_sync:
        result = await db.execute(
            select(Memory).where(Memory.instance_id == data.instance_id)
        )
        existing = result.scalars().all()
        for mem in existing:
            await db.delete(mem)
        await db.commit()

    # 同步新记忆
    for i, entry in enumerate(data.memos):
        try:
            # 检查是否已存在 (通过 memos id 或内容去重)
            if entry.id:
                result = await db.execute(
                    select(Memory).where(
                        Memory.instance_id == data.instance_id,
                        Memory.task_id == f"memos:{entry.id}"
                    )
                )
                existing = result.scalar_one_or_none()
                if existing and not data.full_sync:
                    skipped_count += 1
                    continue

            # 创建记忆
            memory = Memory(
                instance_id=data.instance_id,
                task_id=f"memos:{entry.id}" if entry.id else None,
                memory_type=entry.memory_type,
                content=entry.content,
                tags=entry.tags,
                embedding=entry.embedding
            )
            db.add(memory)
            synced_count += 1

        except Exception as e:
            errors.append({
                "index": i,
                "entry_id": entry.id,
                "error": str(e)
            })

    await db.commit()

    # 更新 Redis 缓存
    if synced_count > 0:
        await redis_client.hset(
            f"instance:{data.instance_id}",
            "last_memos_sync",
            datetime.utcnow().isoformat()
        )

    return MemosSyncResponse(
        status="synced",
        synced_count=synced_count,
        skipped_count=skipped_count,
        errors=errors if errors else None
    )


@router.get("/pull/{instance_id}")
async def pull_memos(
    instance_id: str,
    since: Optional[str] = None,
    limit: int = 100,
    x_instance_token: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    从 Fleet Core 拉取记忆到 memos-local-openclaw-plugin

    返回其他实例共享的记忆
    """
    if not x_instance_token:
        raise HTTPException(status_code=401, detail="Missing instance token")

    if not await verify_instance_token(instance_id, x_instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 构建查询
    stmt = select(Memory).where(Memory.instance_id != instance_id)

    if since:
        try:
            since_dt = datetime.fromisoformat(since)
            stmt = stmt.where(Memory.created_at > since_dt)
        except:
            pass

    stmt = stmt.order_by(Memory.created_at.desc()).limit(limit)

    result = await db.execute(stmt)
    memories = result.scalars().all()

    # 转换为 memos 格式
    memos_entries = []
    for mem in memories:
        memos_entries.append({
            "id": str(mem.id),
            "content": mem.content,
            "tags": mem.tags or [],
            "memory_type": mem.memory_type,
            "instance_id": mem.instance_id,
            "created_at": mem.created_at.isoformat() if mem.created_at else None
        })

    return {
        "memos": memos_entries,
        "count": len(memos_entries),
        "instance_id": instance_id
    }


# ============ 记忆嵌入生成 ============

@router.post("/embed")
async def generate_embeddings(
    instance_id: str,
    instance_token: str,
    memory_ids: Optional[List[int]] = None,
    db: AsyncSession = Depends(get_db)
):
    """
    为记忆生成向量嵌入

    注意: 此接口需要 OpenAI API Key
    或者由客户端生成嵌入后上传
    """
    if not await verify_instance_token(instance_id, instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 获取需要生成嵌入的记忆
    stmt = select(Memory).where(
        Memory.instance_id == instance_id,
        Memory.embedding.is_(None)
    )

    if memory_ids:
        stmt = stmt.where(Memory.id.in_(memory_ids))

    result = await db.execute(stmt)
    memories = result.scalars().all()

    return {
        "status": "pending",
        "message": "Embedding generation requires external API",
        "memories_without_embedding": len(memories),
        "hint": "Generate embeddings locally with OpenAI API and update via /api/memory/save with embedding field"
    }


# ============ 记忆统计 ============

@router.get("/stats/{instance_id}")
async def get_memos_stats(
    instance_id: str,
    x_instance_token: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """获取实例的记忆统计"""
    if not x_instance_token:
        raise HTTPException(status_code=401, detail="Missing instance token")

    if not await verify_instance_token(instance_id, x_instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 统计各类记忆数量
    result = await db.execute(
        select(Memory.memory_type)
        .where(Memory.instance_id == instance_id)
    )
    types = [r[0] for r in result.fetchall()]

    type_counts = {}
    for t in types:
        type_counts[t] = type_counts.get(t, 0) + 1

    # 获取最近同步时间
    last_sync = await redis_client.hget(
        f"instance:{instance_id}",
        "last_memos_sync"
    )

    return {
        "instance_id": instance_id,
        "total_memories": len(types),
        "by_type": type_counts,
        "last_sync": last_sync
    }