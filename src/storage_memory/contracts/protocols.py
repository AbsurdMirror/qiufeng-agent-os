from collections.abc import Mapping
from typing import Protocol

from src.domain.context import (
    ContextBlock,
    ContextLoadRequest,
    ContextLoadResult,
    SystemPromptPart,
)
from src.domain.types import Serializable


class HotMemoryProtocol(Protocol):
    """
    热记忆存储协议。
    负责管理最近的对话上下文，通常具有滑动窗口裁剪特性（基于 Token 长度）。
    """
    max_tokens: int

    async def append_context_block(
        self,
        logic_id: str,
        session_id: str,
        block: ContextBlock,
    ) -> None:
        """追加一条热记忆块，并自动进行滑动窗口截断"""
        raise NotImplementedError

    async def upsert_system_part(
        self,
        logic_id: str,
        session_id: str,
        part: SystemPromptPart,
    ) -> None:
        """更新或插入系统提示词片段（如 base_prompt）"""
        raise NotImplementedError

    async def read_context_snapshot(
        self,
        request: ContextLoadRequest,
    ) -> ContextLoadResult:
        """读取指定会话的上下文快照（含 System Parts 和 History Blocks）"""
        raise NotImplementedError

    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """删除指定会话的所有历史记忆记录"""
        raise NotImplementedError

    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """删除指定 block_id 之后的所有热记忆块"""
        raise NotImplementedError

    async def delete_actor(self, logic_id: str) -> None:
        """删除指定 Actor (logic_id) 的所有历史记忆记录"""
        raise NotImplementedError

    async def persist_runtime_state(
        self,
        logic_id: str,
        session_id: str,
        state: Mapping[str, Serializable],
    ) -> dict[str, Serializable]:
        """持久化编排引擎的运行时状态"""
        raise NotImplementedError

    async def load_runtime_state(self, logic_id: str, session_id: str) -> dict[str, Serializable]:
        """加载上次中断/挂起的运行时状态"""
        raise NotImplementedError


class WarmMemoryProtocol(Protocol):
    """温记忆协议 (向量检索) - 预留"""
    async def search_snippets(self, logic_id: str, query: str, limit: int) -> tuple[str, ...]:
        raise NotImplementedError

    async def delete_history(self, logic_id: str, session_id: str) -> None:
        """清理指定会话的温记忆"""
        raise NotImplementedError


class ColdMemoryProtocol(Protocol):
    """冷记忆协议 (长期归档/事实)"""

    async def archive_block(
        self,
        logic_id: str,
        session_id: str,
        block: ContextBlock,
    ) -> None:
        """归档一个上下文块到长期存储（冷记忆）"""
        raise NotImplementedError

    async def get_facts(self, logic_id: str, actor_id: str) -> dict[str, Serializable]:
        raise NotImplementedError

    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """清理指定会话的冷记忆"""
        raise NotImplementedError

    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """清理指定 block_id 之后的冷记忆块"""
        raise NotImplementedError

    async def delete_actor(self, logic_id: str) -> None:
        """清理指定 Actor (logic_id) 的冷记忆"""
        raise NotImplementedError


class ProfileProtocol(Protocol):
    """画像协议 (用户特征) - 预留"""
    async def get_profile(self, actor_id: str) -> dict[str, Serializable]:
        raise NotImplementedError
