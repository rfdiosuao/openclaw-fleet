"""
任务管理路由
"""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
from typing import List, Optional
import uuid

from app.models.schemas import (
    TaskSubmit, TaskResponse, SubtaskResponse, SuccessResponse
)
from app.services.database import get_db
from app.models.database import Task, Subtask, Instance
from app.services.task_dispatcher import TaskDispatcher
from app.services.websocket_manager import ws_manager
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

router = APIRouter(prefix="/api/task", tags=["task"])


def generate_task_id():
    return f"task-{uuid.uuid4().hex[:12]}"


@router.post("/submit")
async def submit_task(
    data: TaskSubmit,
    db: AsyncSession = Depends(get_db)
):
    """
    提交任务
    1. 创建任务记录
    2. 选择目标实例
    3. 分发任务
    """
    task_id = generate_task_id()

    task = Task(
        id=task_id,
        type=data.type,
        payload=data.payload,
        strategy=data.strategy,
        status="pending"
    )
    db.add(task)
    await db.commit()

    dispatcher = TaskDispatcher(db)
    targets = await dispatcher.select_instances(
        task_type=data.type,
        strategy=data.strategy,
        target_instances=data.target_instances
    )

    if not targets:
        return {
            "task_id": task_id,
            "status": "pending",
            "message": "No available instances, task queued"
        }

    for instance_id in targets:
        subtask_id = f"{task_id}-{instance_id}"
        subtask = Subtask(
            id=subtask_id,
            task_id=task_id,
            instance_id=instance_id,
            payload=data.payload,
            status="dispatched"
        )
        db.add(subtask)

    task.status = "dispatched"
    await db.commit()

    # 通过 WebSocket 实时推送任务给实例
    for instance_id in targets:
        subtask_id = f"{task_id}-{instance_id}"
        await ws_manager.send_to_instance(instance_id, {
            "type": "task_dispatch",
            "task_id": task_id,
            "subtask_id": subtask_id,
            "task_type": data.type,
            "payload": data.payload
        })

    return {
        "task_id": task_id,
        "status": "dispatched",
        "dispatched_to": targets
    }


@router.get("/{task_id}")
async def get_task_status(
    task_id: str,
    db: AsyncSession = Depends(get_db)
) -> TaskResponse:
    """查询任务状态"""
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return TaskResponse.model_validate(task)


@router.get("/{task_id}/subtasks")
async def get_subtasks(
    task_id: str,
    db: AsyncSession = Depends(get_db)
) -> List[SubtaskResponse]:
    """获取任务的子任务列表"""
    result = await db.execute(
        select(Subtask).where(Subtask.task_id == task_id)
    )
    subtasks = result.scalars().all()
    return [SubtaskResponse.model_validate(s) for s in subtasks]


@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    db: AsyncSession = Depends(get_db)
):
    """取消任务"""
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status in ["completed", "failed", "cancelled"]:
        return {"status": task.status, "message": "Task already finished"}

    task.status = "cancelling"
    await db.commit()

    return {"status": "cancelling", "task_id": task_id}


@router.post("/{task_id}/complete")
async def complete_task(
    task_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db)
):
    """
    完成任务
    由实例调用，报告任务完成
    """
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.status = "completed"
    task.completed_at = datetime.utcnow()
    task.result = data.get("result", {})

    await db.commit()

    return {"status": "completed", "task_id": task_id}


@router.post("/{task_id}/fail")
async def fail_task(
    task_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db)
):
    """
    任务失败
    由实例调用，报告任务失败
    """
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.status = "failed"
    task.completed_at = datetime.utcnow()
    task.last_error = data.get("error", "Unknown error")

    await db.commit()

    return {"status": "failed", "task_id": task_id}


@router.post("/submit_direct")
async def submit_task_direct(
    data: dict,
    db: AsyncSession = Depends(get_db)
):
    """
    直接提交任务（供插件使用）
    实例直接创建任务记录，不经过分发逻辑
    """
    task_id = data.get("id") or generate_task_id()

    task = Task(
        id=task_id,
        type=data.get("type", "agent_session"),
        payload=data.get("payload", {}),
        strategy=data.get("strategy", "best_fit"),
        status="running",
        started_at=datetime.utcnow()
    )
    db.add(task)
    await db.commit()

    return {"status": "created", "task_id": task_id}


@router.get("/pending/{instance_id}")
async def get_pending_tasks(
    instance_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    获取分配给指定实例的待执行任务
    插件轮询此接口获取任务
    """
    result = await db.execute(
        select(Subtask).where(
            Subtask.instance_id == instance_id,
            Subtask.status.in_(["dispatched", "pending"])
        )
    )
    subtasks = result.scalars().all()

    tasks = []
    for subtask in subtasks:
        task_result = await db.execute(
            select(Task).where(Task.id == subtask.task_id)
        )
        task = task_result.scalar_one_or_none()
        if task:
            tasks.append({
                "subtask_id": subtask.id,
                "task_id": task.id,
                "type": task.type,
                "payload": subtask.payload or task.payload,
                "created_at": task.created_at.isoformat() if task.created_at else None
            })
            subtask.status = "running"
            subtask.started_at = datetime.utcnow()

    await db.commit()

    return {"tasks": tasks, "count": len(tasks)}


@router.post("/report/{subtask_id}")
async def report_subtask_result(
    subtask_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db)
):
    """
    上报子任务执行结果
    """
    result = await db.execute(
        select(Subtask).where(Subtask.id == subtask_id)
    )
    subtask = result.scalar_one_or_none()

    if not subtask:
        raise HTTPException(status_code=404, detail="Subtask not found")

    subtask.status = data.get("status", "completed")
    subtask.result = data.get("result")
    subtask.error = data.get("error")
    subtask.completed_at = datetime.utcnow()

    await db.commit()

    # 检查任务是否全部完成
    task_result = await db.execute(
        select(Subtask).where(Subtask.task_id == subtask.task_id)
    )
    all_subtasks = task_result.scalars().all()

    all_done = all(s.status in ["completed", "failed"] for s in all_subtasks)
    any_failed = any(s.status == "failed" for s in all_subtasks)

    if all_done:
        task_result = await db.execute(
            select(Task).where(Task.id == subtask.task_id)
        )
        task = task_result.scalar_one_or_none()
        if task:
            task.status = "failed" if any_failed else "completed"
            task.completed_at = datetime.utcnow()
            task.result = {
                "subtasks": [
                    {"id": s.id, "status": s.status, "result": s.result}
                    for s in all_subtasks
                ]
            }
            await db.commit()

    return {"status": "reported", "subtask_id": subtask_id}
