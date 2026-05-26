from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Annotated

from pydantic import Field
from src.channel_gateway.core.session.context import SessionIdResolver
from src.domain.doc_decorators import qfaos_doc
from src.domain.events import UniversalEvent
from src.domain.orchestration import ExecutionEvent, CustomExecutionReturn
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.context.execution_context import SessionExecutionContext
from src.orchestration_engine.context.runtime_context import RuntimeContext


@qfaos_doc.cls(
    id="HubExecutionContext",
    title="HubExecutionContext",
    group="执行上下文",
    order=35,
    summary="Hub 路由函数可用的请求级执行门面。",
)
class HubExecutionContext:
    """Hub 路由函数可用的执行上下文门面。"""

    def __init__(
        self,
        *,
        execution_context: Annotated[
            ExecutionContext,
            Field(description="编排层事件级执行上下文，用于访问状态管理与下游导出能力。"),
        ],
        source_event: Annotated[
            UniversalEvent,
            Field(description="当前请求对应的原始统一事件，供载入运行态与发送链路复用。"),
        ],
        session_id_resolver: Annotated[
            SessionIdResolver,
            Field(description="用于根据 ExecutionEvent 与 logic_id 解析目标 session_id 的函数。"),
        ],
        logic_handlers: Annotated[
            dict[
                str,
                Callable[[ExecutionEvent, ExecutionContext], Awaitable[CustomExecutionReturn]],
            ],
            Field(description="当前 Hub 已注册的 logic_id 到执行处理器映射表。"),
        ],
    ) -> None:
        self.execution_context: ExecutionContext = execution_context
        self.source_event: UniversalEvent = source_event
        self.session_id_resolver: SessionIdResolver = session_id_resolver
        self.logic_handlers: dict[
            str,
            Callable[[ExecutionEvent, ExecutionContext], Awaitable[CustomExecutionReturn]],
        ] = logic_handlers

    @qfaos_doc.method(
        id="HubExecutionContext.run_logic",
        title="run_logic",
        group="执行上下文",
        order=36,
        summary="按给定 logic_id 执行完整的“载入-执行-持久化”闭环。",
    )
    async def run_logic(
        self,
        logic_id: Annotated[str, Field(description="要执行的目标 logic_id。")],
        event: Annotated[ExecutionEvent, Field(description="当前请求对应的轻量执行事件对象。")],
    ) -> Annotated[CustomExecutionReturn, Field(description="目标执行节点返回的结构化结果。")]:
        """按给定 logic_id 执行一次完整闭环，并自动持久化运行态。"""
        runtime_ctx = await self.load_runtime_context(logic_id, event)
        try:
            return await self.execute_loaded(logic_id, event, runtime_ctx)
        finally:
            await self.persist_runtime_context(runtime_ctx)

    @qfaos_doc.method(
        id="HubExecutionContext.load_runtime_context",
        title="load_runtime_context",
        group="执行上下文",
        order=37,
        summary="为目标 logic_id 解析 session 并加载运行时上下文。",
    )
    async def load_runtime_context(
        self,
        logic_id: Annotated[str, Field(description="要加载上下文的目标 logic_id。")],
        event: Annotated[ExecutionEvent, Field(description="当前请求对应的轻量执行事件对象。")],
    ) -> Annotated[RuntimeContext, Field(description="已初始化完成的运行时上下文快照。")]:
        """为目标 logic_id 解析会话并初始化运行时上下文。"""
        session_id = self.session_id_resolver(event, logic_id)
        return await self.execution_context.state_manager.initialize_context(
            trace_id=event.trace_id,
            logic_id=logic_id,
            session_id=session_id,
            event=self.source_event,
        )

    @qfaos_doc.method(
        id="HubExecutionContext.execute_loaded",
        title="execute_loaded",
        group="执行上下文",
        order=38,
        summary="在已有 RuntimeContext 的前提下执行目标 logic 处理器。",
    )
    async def execute_loaded(
        self,
        logic_id: Annotated[str, Field(description="要执行的目标 logic_id。")],
        event: Annotated[ExecutionEvent, Field(description="当前请求对应的轻量执行事件对象。")],
        runtime_ctx: Annotated[RuntimeContext, Field(description="已加载好的目标运行时上下文。")],
    ) -> Annotated[CustomExecutionReturn, Field(description="目标执行节点返回的结构化结果。")]:
        """复用已加载的 RuntimeContext 执行目标 logic 处理器。"""
        handler = self.logic_handlers.get(logic_id)
        if handler is None:
            raise ValueError(f"Logic handler not found for logic_id={logic_id}")

        execution_event = replace(
            event,
            logic_id=logic_id,
            session_id=runtime_ctx.session_id,
        )
        return await handler(execution_event, self.execution_context)

    @qfaos_doc.method(
        id="HubExecutionContext.persist_runtime_context",
        title="persist_runtime_context",
        group="执行上下文",
        order=39,
        summary="持久化指定 RuntimeContext 对应的会话记忆与状态快照。",
    )
    async def persist_runtime_context(self, runtime_ctx: RuntimeContext) -> None:
        """将会话级增量记忆与运行态状态写回存储层。"""
        session_ctx = self.execution_context.get_session_ctx(
            runtime_ctx.logic_id,
            runtime_ctx.session_id,
        )
        await session_ctx.persist_memory()
        await self.execution_context.state_manager.persist_context(runtime_ctx)

    @qfaos_doc.method(
        id="HubExecutionContext.get_session_ctx",
        title="get_session_ctx",
        group="执行上下文",
        order=40,
        summary="获取指定逻辑会话对应的 SessionExecutionContext 门面。",
    )
    def get_session_ctx(
        self,
        logic_id: Annotated[str, Field(description="目标逻辑 ID。")],
        session_id: Annotated[str, Field(description="目标会话 ID。")],
    ) -> Annotated[
        SessionExecutionContext,
        Field(description="与给定 logic_id 和 session_id 绑定的会话级执行上下文。"),
    ]:
        """获取指定逻辑会话的会话级执行上下文门面。"""
        return self.execution_context.get_session_ctx(logic_id, session_id)
