"""
子任务上报路由
"""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
from typing import Optional, Dict

from app.models.database import Subtask, Task
from app.services.database import get_db
from app.services.auth import verify_instance_token
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

router = APIRouter(prefix="/api/subtask", tags=["subtask"])


@router.post("/report")
async def report_subtask(
    subtask_id: str,
    instance_id: str,
    instance_token: str,
    status: str,
    result: Optional[Dict] = None,
    error: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """
    实例上报子任务状态
    """
    # 验证实例Token
    if not await verify_instance_token(instance_id, instance_token, db):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    # 查找子任务
    stmt = select(Subtask).where(Subtask.id == subtask_id)
    result_obj = await db.execute(stmt)
    subtask = result_obj.scalar_one_or_none()

    if not subtask:
        raise HTTPException(status_code=404, detail="Subtask not found")

    # 更新子任务状态
    now = datetime.utcnow()
    subtask.status = status
    subtask.result = result
    subtask.error = error

    if status == "running":
        subtask.started_at = now
    elif status in ["completed", "failed"]:
        subtask.completed_at = now

    await db.commit()

    # 检查父任务状态
    await _update_parent_task_status(subtask.task_id, db)

    return {"status": "updated", "subtask_id": subtask_id}


async def _update_parent_task_status(task_id: str, db: AsyncSession):
    """
    根据子任务状态更新父任务状态
    """
    stmt = select(Subtask).where(Subtask.task_id == task_id)
    result = await db.execute(stmt)
    subtasks = result.scalars().all()

    if not subtasks:
        return

    # 统计状态
    completed = sum(1 for s in subtasks if s.status == "completed")
    failed = sum(1 for s in subtasks if s.status == "failed")
    running = sum(1 for s in subtasks if s.status in ["running", "dispatched"])

    total = len(subtasks)

    # 获取父任务
    stmt = select(Task).where(Task.id == task_id)
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()

    if not task:
        return

    now = datetime.utcnow()

    # 更新父任务状态
    if completed == total:
        task.status = "completed"
        task.completed_at = now
        # 合并结果
        task.result = {
            "subtasks": [s.result for s in subtasks if s.result],
            "summary": f"All {total} subtasks completed"
        }
    elif failed > 0 and (completed + failed) == total:
        task.status = "failed"
        task.completed_at = now
        task.last_error = f"{failed}/{total} subtasks failed"
    elif running > 0:
        task.status = "running"
        if not task.started_at:
            task.started_at = now

    await db.commit()