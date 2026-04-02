"""
记忆管理路由 - Memory Hub
支持: 全文搜索 (pg_trgm), 向量搜索 (pgvector), 记忆同步
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from datetime import datetime
import json

from app.models.schemas import (
    MemorySave, MemoryQuery, MemoryResponse,
    VectorSearchRequest, SuccessResponse
)
from app.services.database import get_db
from app.models.database import Memory, Instance
from app.services.redis_client import redis_client
from app.services.auth import verify_instance_token
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, func
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/api/memory", tags=["memory"])


# ============ 记忆保存 ============

@router.post("/save")
async def save_memory(
    data: MemorySave,
    db: AsyncSession = Depends(get_db)
):
    """
    保存记忆到全局库

    支持:
    - 基本字段保存
    - 可选向量嵌入 (embedding)
    - 自动更新全文搜索向量 (via trigger)
    """
    # 验证实例 Token
    if not await verify_instance_token(data.instance_id, data.instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 创建记忆记录
    memory = Memory(
        instance_id=data.instance_id,
        task_id=data.task_id,
        memory_type=data.memory_type,
        content=data.content,
        tags=data.tags
    )

    # 如果提供了向量嵌入
    if data.embedding:
        try:
            memory.embedding = data.embedding
        except Exception as e:
            # 向量维度不匹配等情况
            pass

    db.add(memory)
    await db.commit()
    await db.refresh(memory)

    # 更新 Redis 缓存（热点记忆）
    cache_key = f"memory:recent:{data.memory_type}"
    await redis_client.lpush(cache_key, memory.id)
    await redis_client.ltrim(cache_key, 0, 99)  # 保留最近 100 条

    # 发布记忆更新通知 (用于订阅同步)
    await redis_client.publish("memory:updates", json.dumps({
        "memory_id": memory.id,
        "instance_id": data.instance_id,
        "memory_type": data.memory_type,
        "action": "save"
    }))

    return {"status": "saved", "memory_id": memory.id}


# ============ 全文搜索 ============

@router.get("/search")
async def search_memory(
    query: str,
    tags: str = None,
    memory_type: str = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    全文搜索记忆

    使用 PostgreSQL pg_trgm 进行模糊匹配
    支持中文分词 (simple tokenizer)
    """
    # 构建基础查询
    stmt = select(Memory)

    # 全文搜索 (使用 pg_trgm 相似度)
    if query:
        # 使用 % 操作符进行模糊匹配
        stmt = stmt.where(
            text("content % :query").bindparams(query=query)
        ).order_by(
            text("similarity(content, :query) DESC").bindparams(query=query)
        )

    # 过滤条件
    if memory_type:
        stmt = stmt.where(Memory.memory_type == memory_type)

    if tags:
        # JSON 数组包含查询
        tag_list = tags.split(",")
        stmt = stmt.where(Memory.tags.contains(tag_list))

    stmt = stmt.limit(limit)

    result = await db.execute(stmt)
    memories = result.scalars().all()

    return [MemoryResponse.model_validate(m) for m in memories]


@router.get("/fts")
async def full_text_search(
    query: str,
    memory_type: str = None,
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    PostgreSQL 全文搜索 (TSVECTOR)

    使用 to_tsquery 进行更精确的全文搜索
    """
    # 构建 tsquery
    # 将查询转换为 tsquery 格式
    ts_query = " & ".join(query.split())

    stmt = text("""
        SELECT id, instance_id, task_id, memory_type, content, tags, created_at,
               ts_rank_cd(content_tsvector, to_tsquery('simple', :query)) as rank
        FROM memories
        WHERE content_tsvector @@ to_tsquery('simple', :query)
        ORDER BY rank DESC
        LIMIT :limit
    """)

    params = {"query": ts_query, "limit": limit}

    if memory_type:
        stmt = text("""
            SELECT id, instance_id, task_id, memory_type, content, tags, created_at,
                   ts_rank_cd(content_tsvector, to_tsquery('simple', :query)) as rank
            FROM memories
            WHERE content_tsvector @@ to_tsquery('simple', :query)
            AND memory_type = :memory_type
            ORDER BY rank DESC
            LIMIT :limit
        """)
        params["memory_type"] = memory_type

    result = await db.execute(stmt, params)
    rows = result.fetchall()

    memories = []
    for row in rows:
        memories.append(MemoryResponse(
            id=row.id,
            instance_id=row.instance_id,
            task_id=row.task_id,
            memory_type=row.memory_type,
            content=row.content,
            tags=row.tags or [],
            created_at=row.created_at
        ))

    return memories


# ============ 向量搜索 ============

@router.post("/vector_search")
async def vector_search(
    data: VectorSearchRequest,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    向量相似度搜索

    使用 pgvector 的余弦距离进行语义相似度搜索
    需要提供查询向量 (embedding)
    """
    # 检查向量长度
    if len(data.embedding) != 1536:
        raise HTTPException(
            status_code=400,
            detail=f"Embedding dimension must be 1536, got {len(data.embedding)}"
        )

    # 构建向量搜索查询
    embedding_str = f"[{','.join(map(str, data.embedding))}]"

    stmt = text("""
        SELECT id, instance_id, task_id, memory_type, content, tags, created_at,
               1 - (embedding <=> :embedding::vector) as similarity
        FROM memories
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> :embedding::vector
        LIMIT :limit
    """)

    params = {"embedding": embedding_str, "limit": data.limit}

    # 添加过滤条件
    if data.memory_type or data.tags:
        conditions = ["embedding IS NOT NULL"]

        if data.memory_type:
            conditions.append("memory_type = :memory_type")
            params["memory_type"] = data.memory_type

        if data.tags:
            conditions.append("tags @> :tags::jsonb")
            params["tags"] = json.dumps(data.tags)

        stmt = text(f"""
            SELECT id, instance_id, task_id, memory_type, content, tags, created_at,
                   1 - (embedding <=> :embedding::vector) as similarity
            FROM memories
            WHERE {' AND '.join(conditions)}
            ORDER BY embedding <=> :embedding::vector
            LIMIT :limit
        """)

    result = await db.execute(stmt, params)
    rows = result.fetchall()

    memories = []
    for row in rows:
        memories.append(MemoryResponse(
            id=row.id,
            instance_id=row.instance_id,
            task_id=row.task_id,
            memory_type=row.memory_type,
            content=row.content,
            tags=row.tags or [],
            similarity=float(row.similarity) if row.similarity else None,
            created_at=row.created_at
        ))

    return memories


# ============ 记忆同步协议 ============

@router.get("/sync/pull")
async def pull_memories(
    instance_id: str,
    since: str = None,  # ISO 时间戳
    memory_types: str = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    拉取记忆 (同步协议)

    实例可以拉取其他实例产生的记忆
    - since: 只拉取该时间之后的记忆
    - memory_types: 过滤记忆类型
    """
    stmt = select(Memory).where(Memory.instance_id != instance_id)

    if since:
        try:
            since_dt = datetime.fromisoformat(since)
            stmt = stmt.where(Memory.created_at > since_dt)
        except:
            pass

    if memory_types:
        types = memory_types.split(",")
        stmt = stmt.where(Memory.memory_type.in_(types))

    stmt = stmt.order_by(Memory.created_at.desc()).limit(limit)

    result = await db.execute(stmt)
    memories = result.scalars().all()

    return [MemoryResponse.model_validate(m) for m in memories]


@router.post("/sync/batch_save")
async def batch_save_memories(
    memories: List[MemorySave],
    db: AsyncSession = Depends(get_db)
):
    """
    批量保存记忆 (同步协议)

    用于实例批量上传本地记忆到全局库
    """
    saved_count = 0
    errors = []

    for i, data in enumerate(memories):
        try:
            if not await verify_instance_token(data.instance_id, data.instance_token, db):
                errors.append({"index": i, "error": "Invalid token"})
                continue

            memory = Memory(
                instance_id=data.instance_id,
                task_id=data.task_id,
                memory_type=data.memory_type,
                content=data.content,
                tags=data.tags,
                embedding=data.embedding if data.embedding else None
            )
            db.add(memory)
            saved_count += 1

        except Exception as e:
            errors.append({"index": i, "error": str(e)})

    await db.commit()

    return {
        "status": "batch_saved",
        "saved_count": saved_count,
        "total": len(memories),
        "errors": errors if errors else None
    }


@router.get("/sync/subscribe/{instance_id}")
async def get_subscription_feed(
    instance_id: str,
    last_id: int = 0,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """
    订阅记忆更新 (轮询模式)

    实例可以定期轮询获取新记忆
    - last_id: 上次获取的最后一条记忆 ID
    """
    stmt = select(Memory).where(
        Memory.id > last_id,
        Memory.instance_id != instance_id
    ).order_by(Memory.id.asc()).limit(50)

    result = await db.execute(stmt)
    memories = result.scalars().all()

    return [MemoryResponse.model_validate(m) for m in memories]


# ============ 记忆类型管理 ============

@router.get("/types")
async def get_memory_types():
    """获取支持的记忆类型"""
    return {
        "types": [
            {
                "name": "decision",
                "description": "架构决策记录",
                "retention": "permanent",
                "sync": True
            },
            {
                "name": "finding",
                "description": "调查发现",
                "retention": "medium_term",
                "sync": True
            },
            {
                "name": "context",
                "description": "项目上下文",
                "retention": "permanent",
                "sync": True
            },
            {
                "name": "code_pattern",
                "description": "代码模式（向量搜索）",
                "retention": "permanent",
                "vector_indexed": True,
                "sync": True
            },
            {
                "name": "ephemeral",
                "description": "临时会话记忆",
                "retention": "short_term",
                "sync": False
            }
        ]
    }


# ============ 辅助接口 ============

@router.get("/recent")
async def get_recent_memories(
    limit: int = 10,
    memory_type: str = None,
    db: AsyncSession = Depends(get_db)
) -> List[MemoryResponse]:
    """获取最近记忆"""
    stmt = select(Memory).order_by(Memory.created_at.desc())

    if memory_type:
        stmt = stmt.where(Memory.memory_type == memory_type)

    stmt = stmt.limit(limit)

    result = await db.execute(stmt)
    memories = result.scalars().all()

    return [MemoryResponse.model_validate(m) for m in memories]


@router.get("/{memory_id}")
async def get_memory(
    memory_id: int,
    db: AsyncSession = Depends(get_db)
) -> MemoryResponse:
    """获取单条记忆详情"""
    result = await db.execute(
        select(Memory).where(Memory.id == memory_id)
    )
    memory = result.scalar_one_or_none()

    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")

    return MemoryResponse.model_validate(memory)


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: int,
    instance_id: str,
    instance_token: str,
    db: AsyncSession = Depends(get_db)
):
    """删除记忆 (仅限创建者)"""
    if not await verify_instance_token(instance_id, instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    result = await db.execute(
        select(Memory).where(Memory.id == memory_id)
    )
    memory = result.scalar_one_or_none()

    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")

    if memory.instance_id != instance_id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this memory")

    await db.delete(memory)
    await db.commit()

    return {"status": "deleted", "memory_id": memory_id}