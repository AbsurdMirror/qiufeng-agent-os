from __future__ import annotations

import asyncio
from dataclasses import replace

from src.channel_gateway.core.session.context import SessionIdResolver, default_session_id_resolver
from src.channel_gateway.exports import ChannelGatewayExports
from src.domain.events import UniversalEvent
from src.domain.orchestration import ExecutionEvent, HubRouteReturn
from src.observability_hub.exports import ObservabilityHubExports
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.context.hub_execution_context import HubExecutionContext
from src.orchestration_engine.contracts import CustomExecutionHandler, HubRouteHandler


class OrchestrationHub:
    """QFAOS 编排层唯一主体。"""

    def __init__(
        self,
        *,
        execution_context: ExecutionContext,
        channel_gateway: ChannelGatewayExports,
        observability: ObservabilityHubExports,
        default_logic_id: str = "default_logic",
        session_id_resolver: SessionIdResolver = default_session_id_resolver,
    ) -> None:
        self.execution_context: ExecutionContext = execution_context
        self.channel_gateway: ChannelGatewayExports = channel_gateway
        self.observability: ObservabilityHubExports = observability
        self.default_logic_id: str = default_logic_id
        self._session_id_resolver: SessionIdResolver = session_id_resolver
        self._logic_handlers: dict[str, CustomExecutionHandler] = {}
        self._route_handler: HubRouteHandler | None = None

    def register_logic_handler(self, logic_id: str, handler: CustomExecutionHandler) -> None:
        self._logic_handlers[logic_id] = handler

    def register_route_handler(self, handler: HubRouteHandler) -> None:
        self._route_handler = handler

    def register_session_id_resolver(self, resolver: SessionIdResolver) -> None:
        self._session_id_resolver = resolver

    def run(self) -> None:
        self.start()

    def start(self) -> None:
        if self._route_handler is None and self.default_logic_id not in self._logic_handlers:
            raise RuntimeError("OrchestrationHub.start 要求至少注册 Hub 路由或 default_logic 执行器。")

        self.channel_gateway.run_channel(
            self.dispatch,
            self.observability,
        )

    def dispatch(self, event: UniversalEvent) -> None:
        try:
            loop = asyncio.get_running_loop()
            _ = loop.create_task(self.dispatch_async(event))
        except RuntimeError:
            _ = asyncio.run(self.dispatch_async(event))

    async def dispatch_async(self, event: UniversalEvent) -> HubRouteReturn:
        trace_id = self.observability.trace_id_generator()
        provisional_event = ExecutionEvent.from_universal(
            event,
            trace_id=trace_id,
            logic_id=self.default_logic_id,
            session_id="",
        )
        session_id = self._session_id_resolver(
            provisional_event,
            self.default_logic_id,
        )
        execution_event = replace(
            provisional_event,
            session_id=session_id,
        )

        if self._route_handler is not None:
            return await self._route_handler(
                execution_event,
                self._create_hub_execution_context(event),
            )

        return await self._create_hub_execution_context(event).run_logic(
            self.default_logic_id,
            execution_event,
        )

    def _create_hub_execution_context(self, source_event: UniversalEvent) -> HubExecutionContext:
        return HubExecutionContext(
            execution_context=self.execution_context,
            source_event=source_event,
            session_id_resolver=self._session_id_resolver,
            logic_handlers=self._logic_handlers,
        )
