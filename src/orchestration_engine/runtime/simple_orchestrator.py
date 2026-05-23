import asyncio
import logging
from typing import override

from src.domain.events import UniversalEvent
from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.contracts import CustomExecutionHandler
from src.orchestration_engine.runtime.base_orchestrator import BaseOrchestrator
import src.qfaos.config as config

class SimpleOrchestrator(BaseOrchestrator):
    """
    简单编排器实现。
    
    它负责将原始渠道事件转化为业务逻辑执行，并管理整个执行生命周期的闭环。
    与未来复杂的基于图（Graph）的编排器不同，它仅支持单一的自定义处理器入口。
    """

    _execution_context: ExecutionContext
    _execute_handler: CustomExecutionHandler | None
    
    _logic_id: str
    _model_name: str
    _channel_config: config.channel.Feishu | config.channel.HTTP | config.channel.Python

    def __init__(
        self,
        *,
        execution_context: ExecutionContext,
        logic_id: str,
        model_name: str,
        channel_config: config.channel.Feishu | config.channel.HTTP | config.channel.Python,
    ) -> None:
        self._execution_context = execution_context
        self._logic_id = logic_id
        self._model_name = model_name
        self._channel_config = channel_config
        self._execute_handler = None

    @override
    def register_handler(self, handler: CustomExecutionHandler) -> None:
        """注册自定义业务逻辑处理器。"""
        self._execute_handler = handler

    @override
    def run(self) -> None:
        """启动编排引擎运行内核，开始监听并处理事件。"""
        if self._execute_handler is None:
            raise RuntimeError("SimpleOrchestrator.run 要求在启动前必须先注册 handler。")
        
        self._execution_context.channel_gateway.run_channel(
            self.execute,
            self._execution_context.observability,
        )

    @override
    def execute(self, event: UniversalEvent) -> None:
        """执行单次智能体编排任务。兼容同步调用并自动处理异步生命周期。"""
        try:
            # 尝试在现有事件循环中创建任务
            loop = asyncio.get_running_loop()
            _ = loop.create_task(self.execute_async(event))
        except RuntimeError:
            # 如果没有运行中的循环，则启动新循环（通常用于非异步主线程）
            asyncio.run(self.execute_async(event))

    @override
    async def execute_async(self, event: UniversalEvent) -> None:
        """异步执行内核：加载上下文 -> 执行业务 -> 自动持久化。"""
        if self._execute_handler is None:
            return

        # trace_id 必须是系统内部为“本次请求”生成的唯一追踪号，
        # 不能复用任何平台原始标识，否则会混淆“外部事件”和“内部追踪”两个维度。
        trace_id = self._execution_context.observability.trace_id_generator()

        # session_id 统一委托给网关层的解析策略。
        # 这样用户后续只需要替换 resolver，就能决定“按用户/按群/全局”如何切会话。
        session_id = self._execution_context.channel_gateway.session_id_resolver(
            event,
            self._logic_id,
        )

        # http_sender = self._execution_context.channel_gateway.http_debug_sender
        # if (
        #     self._execution_context.channel_gateway.active_channel == config.channel.Channel.HTTP
        #     and http_sender is not None
        # ):
        #     http_sender.attach_execution_metadata(
        #         trace_id=trace_id,
        #         session_id=session_id,
        #     )

        try:
            # 1. 自动初始化运行时状态 (Memory & State Loading)
            runtime_ctx = await self._execution_context.state_manager.initialize_context(
                trace_id=trace_id,
                logic_id=self._logic_id,
                session_id=session_id,
                event=event,
                model_name=self._model_name,
            )

            # 2. 执行自定义业务逻辑
            execution_event = ExecutionEvent.from_universal(
                event,
                trace_id=trace_id,
                logic_id=self._logic_id,
                session_id=session_id,
            )
            self._execution_context.observability.record(
                trace_id,
                "SimpleOrchestrator.execute_handler",
                {
                    "execution_event": execution_event.serialize(),
                },
                "INFO"
            )
            await self._execute_handler(execution_event, self._execution_context)

            # 3. 自动持久化执行后的状态与增量记忆
            session_ctx = self._execution_context.get_session_ctx(self._logic_id, session_id)
            await session_ctx.persist_memory()
            await self._execution_context.state_manager.persist_context(runtime_ctx)

        except Exception as exc:
            self._execution_context.observability.record(
                trace_id,
                "oe.simple_orchestrator.error",
                {
                    "error": str(exc),
                    "session_id": session_id,
                    "actor_id": event.actor_id,
                },
                "ERROR",
            )
            logging.exception(f"SimpleOrchestrator execution failed for session {session_id}")
