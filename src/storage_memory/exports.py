from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.context import (
    ContextBlock,
    ContextLoadRequest,
    ContextLoadResult,
    SystemPromptPart,
)
from src.domain.types import Serializable
from .internal.manager import StorageMemoryManager


@dataclass(frozen=True)
class StorageMemoryExports:
    """
    存储与记忆层的强类型模块导出容器。
    
    设计意图：
    将存储层的核心功能（热记忆存取、冷记忆归档、状态持久化）以强类型方法的形式暴露给其他层。
    使用方法而非变量，以支持 IDE 的“跳转到定义”功能，提升开发体验。
    """
    layer: str
    status: str
    
    # 核心管理类实例
    manager: StorageMemoryManager

    async def append_context_block(self, logic_id: str, session_id: str, block: ContextBlock) -> None:
        """
        向指定会话追加一个新的上下文块。
        """
        await self.manager.append_context_block(logic_id, session_id, block)

    async def archive_context_block(self, logic_id: str, session_id: str, block: ContextBlock) -> None:
        """
        将指定的上下文块归档到冷存储。
        """
        await self.manager.archive_context_block(logic_id, session_id, block)

    async def read_context_snapshot(self, request: ContextLoadRequest) -> ContextLoadResult:
        """
        读取指定会话的上下文快照（包含系统提示词和历史记录）。
        """
        return await self.manager.read_context_snapshot(request)

    async def upsert_system_part(self, logic_id: str, session_id: str, part: SystemPromptPart) -> None:
        """
        更新或插入系统提示词片段。
        """
        await self.manager.upsert_system_part(logic_id, session_id, part)

    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """
        删除指定会话的所有历史记录。
        """
        await self.manager.delete_session(logic_id, session_id)

    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """
        删除指定 block_id 之后的所有历史记录。
        """
        await self.manager.delete_blocks_after(logic_id, session_id, block_id)

    async def delete_actor(self, logic_id: str) -> None:
        """
        删除指定 Actor 的所有历史记录。
        """
        await self.manager.delete_actor(logic_id)

    async def persist_runtime_state(
        self, logic_id: str, session_id: str, state: Mapping[str, Serializable]
    ) -> dict[str, Serializable]:
        """
        持久化当前运行时的状态字典。
        """
        return await self.manager.persist_runtime_state(logic_id, session_id, state)

    async def load_runtime_state(self, logic_id: str, session_id: str) -> dict[str, Serializable]:
        """
        加载指定会话的运行时状态字典。
        """
        return await self.manager.load_runtime_state(logic_id, session_id)
