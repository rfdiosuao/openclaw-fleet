"""
任务分发服务
"""
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.database import Instance


class TaskDispatcher:
    """任务分发器"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def select_instances(
        self,
        task_type: str,
        strategy: str = "parallel",
        target_instances: Optional[List[str]] = None
    ) -> List[str]:
        """
        根据任务类型和策略选择目标实例

        Args:
            task_type: 任务类型
            strategy: 分发策略 (parallel, sequential, broadcast)
            target_instances: 指定的目标实例列表

        Returns:
            选中的实例ID列表
        """
        # 如果指定了目标实例，直接返回
        if target_instances:
            return target_instances

        # 查询可用实例
        result = await self.db.execute(
            select(Instance).where(
                Instance.status == "online",
                Instance.current_load < Instance.capacity
            )
        )
        available = result.scalars().all()

        if not available:
            return []

        # 根据能力筛选
        # TODO: 根据task_type匹配capabilities

        # 根据策略选择
        if strategy == "parallel":
            # 并行：选择所有可用实例，按负载排序
            sorted_instances = sorted(available, key=lambda x: x.current_load)
            return [i.id for i in sorted_instances]

        elif strategy == "best_fit":
            # 最佳匹配：选择负载最低的单个实例
            best = min(available, key=lambda x: x.current_load)
            return [best.id]

        elif strategy == "broadcast":
            # 广播：发送给所有在线实例
            return [i.id for i in available]

        else:
            # 默认：选择第一个可用实例
            return [available[0].id] if available else []