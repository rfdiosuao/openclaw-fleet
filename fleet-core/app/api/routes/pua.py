"""
PUA 循环路由 - 持续优化迭代

实现持续改进模式，驱动 AI 穷尽所有方案直到无法改进。
"""
from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
from typing import List, Optional
import uuid
import json

from app.models.schemas import (
    PUALoopTask, PUALoopProgress, SuccessResponse
)
from app.services.database import get_db
from app.models.database import Task, Subtask, Memory
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

router = APIRouter(prefix="/api/pua", tags=["pua"])

# PUA 话术模板
PUA_PROMPTS = {
    "level_1": {
        "name": "温和鼓励",
        "prompt": """这是一个不错的开始，但我相信你还能做得更好。
让我给你一些建议：
1. 重新审视核心问题，是否真正解决了根本需求？
2. 边界条件是否都考虑到了？
3. 代码的可维护性如何？

再试一次，我相信你能做得更好。""",
    },
    "level_2": {
        "name": "温和失望",
        "prompt": """坦白说，这个结果没有达到我的预期。
我记得你之前的表现更好。是不是有什么地方你没注意到？

让我明确指出问题：
- 这个方案还有明显的漏洞
- 性能/安全性/可读性 还有提升空间
- 你确定这是你最好的水平吗？

再想想，一定有更好的方法。""",
    },
    "level_3": {
        "name": "灵魂拷问",
        "prompt": """我需要你认真回答几个问题：
1. 你真的穷尽了所有可能的方案吗？
2. 你是不是在回避某些困难的问题？
3. 如果这是你自己的项目，你会满意这个结果吗？

这不是时间的问题，是态度的问题。
我相信你的能力，但我需要看到你的诚意。

重新来过，这次我要看到真正的进步。""",
    },
    "level_4": {
        "name": "绩效审视",
        "prompt": """我要坦率地告诉你，这个表现让我很失望。
我不是在苛刻，这是对你能力的真实反馈。

问题清单：
□ 你是否真的理解了需求？
□ 你是否尝试了所有可能的方案？
□ 你是否认真检查了自己的代码？
□ 你是否考虑了边界情况和错误处理？

如果你的回答有任何犹豫，那就是问题所在。

我不需要解释，我需要结果。证明你配得上这个级别。""",
    },
    "level_5": {
        "name": "毕业警告",
        "prompt": """这是最后一次机会。

我已经给了你足够的时间和提示，但结果依然没有实质性改进。
要么你现在立刻展示出真正的能力，要么我们需要重新评估这个团队的配置。

这不是威胁，这是现实。
在职场，结果就是一切。没有借口，只有交付。

最后一次：
- 重新审视整个问题
- 找到真正的痛点
- 给出一个让人无法拒绝的解决方案

你只有这一次机会。""",
    },
}

# 改进评估关键词
IMPROVEMENT_INDICATORS = {
    "positive": [
        "优化", "改进", "提升", "重构", "增强", "完善",
        "修复", "解决", "添加", "实现", "更新", "精简",
        "optimize", "improve", "enhance", "refactor", "fix"
    ],
    "negative": [
        "暂时", "可能", "也许", "尝试", "不确定",
        "maybe", "might", "try", "temporary", "workaround"
    ]
}


def generate_pua_id():
    return f"pua-{uuid.uuid4().hex[:12]}"


def calculate_improvement(previous: str, current: str) -> float:
    """
    计算改进幅度
    基于内容长度、关键词密度、结构完整性等指标
    """
    if not previous:
        return 1.0  # 第一次迭代，算作 100% 改进

    # 简单的改进评估算法
    prev_len = len(previous)
    curr_len = len(current)

    # 长度增长 (有上限)
    length_improvement = min((curr_len - prev_len) / max(prev_len, 1), 0.5)

    # 关键词密度
    positive_count = sum(1 for kw in IMPROVEMENT_INDICATORS["positive"]
                        if kw in current.lower())
    negative_count = sum(1 for kw in IMPROVEMENT_INDICATORS["negative"]
                        if kw in current.lower())

    keyword_score = (positive_count - negative_count * 0.5) * 0.1

    # 结构评估 (是否有清晰的段落、列表等)
    structure_score = 0.0
    if "```" in current:
        structure_score += 0.1
    if "##" in current or "1." in current or "- " in current:
        structure_score += 0.1
    if "因为" in current or "所以" in current or "因此" in current:
        structure_score += 0.05

    total = length_improvement + keyword_score + structure_score
    return max(0.0, min(1.0, total))


def get_pua_prompt(level: int, iteration: int) -> str:
    """根据迭代次数和失败次数选择 PUA 话术"""
    level_key = f"level_{min(level, 5)}"
    prompt_data = PUA_PROMPTS.get(level_key, PUA_PROMPTS["level_1"])

    return f"""
## 迭代 #{iteration}

{prompt_data['prompt']}

---
*[{prompt_data['name']}]*

请基于上一次的结果进行改进，直接给出优化后的完整方案。
"""


@router.post("/start")
async def start_pua_loop(
    data: PUALoopTask,
    db: AsyncSession = Depends(get_db)
):
    """
    启动 PUA 循环

    接收一个基础任务，开始持续优化迭代。
    """
    pua_id = generate_pua_id()

    # 创建 PUA 记录
    task = Task(
        id=pua_id,
        type="pua_loop",
        payload={
            "base_task": data.base_task.model_dump(),
            "max_duration": data.max_duration,
            "no_improvement_threshold": data.no_improvement_threshold,
            "improvement_threshold": data.improvement_threshold,
        },
        strategy="pua_loop",
        status="running",
        started_at=datetime.utcnow()
    )
    db.add(task)
    await db.commit()

    # 生成第一轮 PUA 提示
    initial_prompt = get_pua_prompt(1, 1)

    return {
        "pua_id": pua_id,
        "status": "started",
        "iteration": 1,
        "prompt": initial_prompt,
        "max_duration": data.max_duration,
        "message": "PUA 循环已启动，请执行第一轮迭代"
    }


@router.post("/iterate/{pua_id}")
async def submit_iteration(
    pua_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db)
):
    """
    提交迭代结果

    实例提交当前迭代的结果，系统评估改进幅度并决定是否继续。
    """
    result = await db.execute(
        select(Task).where(Task.id == pua_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="PUA loop not found")

    if task.status != "running":
        return {
            "status": task.status,
            "message": f"PUA loop already {task.status}"
        }

    # 获取当前状态
    payload = task.payload or {}
    current_iteration = payload.get("current_iteration", 0) + 1
    no_improvement_count = payload.get("no_improvement_count", 0)
    previous_result = payload.get("last_result", "")
    improvement_threshold = payload.get("improvement_threshold", 0.05)
    no_improvement_threshold = payload.get("no_improvement_threshold", 3)
    max_duration = payload.get("max_duration", 30)

    # 计算改进幅度
    current_result = data.get("result", "")
    improvement = calculate_improvement(previous_result, current_result)

    # 更新状态
    payload["current_iteration"] = current_iteration
    payload["last_result"] = current_result
    payload["last_improvement"] = improvement

    # 判断是否继续
    should_continue = True
    pua_level = min(current_iteration, 5)

    if improvement < improvement_threshold:
        no_improvement_count += 1
        payload["no_improvement_count"] = no_improvement_count
        pua_level = min(no_improvement_count + 1, 5)
    else:
        no_improvement_count = 0
        payload["no_improvement_count"] = 0

    # 检查终止条件
    if no_improvement_count >= no_improvement_threshold:
        should_continue = False
        task.status = "completed"
        task.completed_at = datetime.utcnow()
        task.result = {
            "final_result": current_result,
            "iterations": current_iteration,
            "final_improvement": improvement,
            "termination_reason": "no_improvement"
        }

    # 检查时间限制
    elapsed = (datetime.utcnow() - task.started_at).total_seconds() / 60
    if elapsed >= max_duration:
        should_continue = False
        task.status = "completed"
        task.completed_at = datetime.utcnow()
        task.result = {
            "final_result": current_result,
            "iterations": current_iteration,
            "elapsed_minutes": elapsed,
            "termination_reason": "timeout"
        }

    task.payload = payload
    await db.commit()

    # 保存迭代记录到记忆库
    memory = Memory(
        instance_id=data.get("instance_id", "pua_loop"),
        task_id=pua_id,
        memory_type="finding",
        content=f"PUA 迭代 #{current_iteration}: 改进幅度 {improvement:.2%}\n{current_result[:500]}",
        tags=["pua", "iteration", f"level_{pua_level}"]
    )
    db.add(memory)
    await db.commit()

    if should_continue:
        next_prompt = get_pua_prompt(pua_level, current_iteration + 1)
        return {
            "status": "continue",
            "iteration": current_iteration,
            "improvement": improvement,
            "pua_level": pua_level,
            "prompt": next_prompt,
            "no_improvement_count": no_improvement_count,
            "message": "继续迭代，追求更好的结果"
        }
    else:
        return {
            "status": "completed",
            "iterations": current_iteration,
            "final_improvement": improvement,
            "result": task.result,
            "message": "PUA 循环完成，已达到最佳结果"
        }


@router.get("/progress/{pua_id}")
async def get_pua_progress(
    pua_id: str,
    db: AsyncSession = Depends(get_db)
) -> PUALoopProgress:
    """获取 PUA 循环进度"""
    result = await db.execute(
        select(Task).where(Task.id == pua_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="PUA loop not found")

    payload = task.payload or {}

    elapsed = 0
    if task.started_at:
        elapsed = int((datetime.utcnow() - task.started_at).total_seconds())

    return PUALoopProgress(
        task_id=pua_id,
        iteration=payload.get("current_iteration", 0),
        elapsed_time=elapsed,
        max_duration=payload.get("max_duration", 30),
        improvement=payload.get("last_improvement", 0.0),
        current_best=payload.get("last_result"),
        last_critique=None
    )


@router.get("/prompts")
async def list_pua_prompts():
    """列出所有 PUA 话术等级"""
    return {
        "levels": [
            {
                "level": int(k.split("_")[1]),
                "name": v["name"],
                "description": v["prompt"][:100] + "..."
            }
            for k, v in sorted(PUA_PROMPTS.items(), key=lambda x: x[0])
        ]
    }


@router.get("/prompt/{level}")
async def get_prompt_by_level(level: int, iteration: int = 1):
    """获取指定等级的 PUA 提示词"""
    if level < 1 or level > 5:
        raise HTTPException(status_code=400, detail="Level must be 1-5")

    prompt = get_pua_prompt(level, iteration)
    return {
        "level": level,
        "iteration": iteration,
        "prompt": prompt
    }


@router.post("/stop/{pua_id}")
async def stop_pua_loop(
    pua_id: str,
    db: AsyncSession = Depends(get_db)
):
    """手动停止 PUA 循环"""
    result = await db.execute(
        select(Task).where(Task.id == pua_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="PUA loop not found")

    if task.status != "running":
        return {"status": task.status, "message": "Already stopped"}

    payload = task.payload or {}
    task.status = "completed"
    task.completed_at = datetime.utcnow()
    task.result = {
        "final_result": payload.get("last_result"),
        "iterations": payload.get("current_iteration", 0),
        "termination_reason": "manual_stop"
    }

    await db.commit()

    return {
        "status": "stopped",
        "iterations": payload.get("current_iteration", 0),
        "result": task.result
    }