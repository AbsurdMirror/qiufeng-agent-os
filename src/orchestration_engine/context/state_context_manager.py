import copy
import logging
from collections.abc import Mapping
from typing import cast

from src.domain.context import ContextLoadRequest, RuntimeMemorySnapshot
from src.domain.events import UniversalEvent
from src.orchestration_engine.context.runtime_context import RuntimeContext
from src.storage_memory.exports import StorageMemoryExports
from src.domain.types import Serializable
from src.model_provider.exports import ModelProviderExports


class StateContextManager:
    """
    状态与运行时上下文管理器 (State & Runtime Context Manager)
    """
    def __init__(
        self,
        storage_memory: StorageMemoryExports,
        model_provider: ModelProviderExports,
        default_load_context_token_count: int = 1_000_000,
    ):
        self._storage_memory: StorageMemoryExports = storage_memory
        self._model_provider: ModelProviderExports = model_provider
        self._default_load_context_token_count: int = default_load_context_token_count
        # 按 (logic_id, session_id) 双键索引 RuntimeContext。
        # 旧实现仅按 session_id 建索引，会在多业务逻辑共用相同 session_id 时互相覆盖。
        self._contexts: dict[tuple[str, str], RuntimeContext] = {}

    @property
    def model_router(self) -> ModelProviderExports:
        return self._model_provider

    async def initialize_context(
        self,
        trace_id: str,
        logic_id: str,
        session_id: str,
        event: UniversalEvent,
        model_name: str | None = None,
        load_context_token_count: int | None = None,
    ) -> RuntimeContext:
        """
        OE-P0-04: 记忆读取 (Memory Loading)
        """
        _ = model_name
        resolved_load_context_token_count = (
            load_context_token_count
            if load_context_token_count is not None
            else self._default_load_context_token_count
        )

        # 1. 构造加载请求。
        # 初始化 RuntimeContext 时只控制“加载多少历史”，
        # 不再在编排层按模型窗口预算裁剪。
        load_request = ContextLoadRequest(
            logic_id=logic_id,
            session_id=session_id,
            actor_id=event.actor_id,
            include_profile_patch=True,
            include_memory_snippets=True,
            max_loaded_tokens=resolved_load_context_token_count,
        )

        # 2. 加载持久化状态。
        persisted_state = await self._storage_memory.load_runtime_state(logic_id, session_id)

        # 3. 加载上下文快照 (包含逻辑块与系统片段)。
        load_result = await self._storage_memory.read_context_snapshot(load_request)

        # 4. 组装 Memory 快照。
        memory_snapshot = RuntimeMemorySnapshot(
            system_parts=list(load_result.system_parts),
            history_blocks=list(load_result.history_blocks)
        )

        # 5. 初始化 RuntimeContext。
        ctx = RuntimeContext(
            trace_id=trace_id,
            logic_id=logic_id,
            session_id=session_id,
            load_context_token_count=resolved_load_context_token_count,
            event=event,
            memory=memory_snapshot,
            state=persisted_state,
            model_configs=copy.deepcopy(self._model_provider.get_default_model_configs()),
        )
        
        # 存入缓存。这里必须使用 (logic_id, session_id) 作为联合主键。
        self._contexts[self._build_context_key(logic_id, session_id)] = ctx
        return ctx

    def get_context(self, logic_id: str, session_id: str) -> RuntimeContext | None:
        """根据 logic_id + session_id 获取缓存中的上下文。"""
        return self._contexts.get(self._build_context_key(logic_id, session_id))

    def remove_context(self, logic_id: str, session_id: str) -> None:
        """从缓存中移除指定逻辑会话的上下文。"""
        context_key = self._build_context_key(logic_id, session_id)
        if context_key in self._contexts:
            del self._contexts[context_key]

    def update_context(self, ctx: RuntimeContext, updates: Mapping[str, Serializable]) -> None:
        """
        OE-P0-05: 上下文维护 (Context Maintenance)
        """
        for key, value in updates.items():
            ctx.set_state(key, value)

    async def persist_context(self, ctx: RuntimeContext) -> None:
        """
        OE-P0-06: 状态持久化 (State Persistence)
        """
        snapshot = ctx.snapshot()
        state_to_persist = copy.deepcopy(snapshot["state"])

        try:
            _ = await self._storage_memory.persist_runtime_state(
                ctx.logic_id,
                ctx.session_id,
                cast(Mapping[str, Serializable], state_to_persist)
            )
        except Exception as e:
            logging.error(f"Failed to persist runtime state for session {ctx.session_id}: {e}")

    @staticmethod
    def _build_context_key(logic_id: str, session_id: str) -> tuple[str, str]:
        """
        构建运行时上下文缓存键。

        之所以显式抽成函数，而不是在各处手写 `(logic_id, session_id)`，
        是为了让“缓存命名空间与存储命名空间一致”这件事更加直观可维护。
        """
        return logic_id, session_id
