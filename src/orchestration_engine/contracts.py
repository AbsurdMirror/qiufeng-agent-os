from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeAlias

from src.domain.orchestration import ExecutionEvent, CustomExecutionReturn, HubRouteReturn
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.context.hub_execution_context import HubExecutionContext

HubRouteHandler: TypeAlias = Callable[[ExecutionEvent, HubExecutionContext], Awaitable[HubRouteReturn]]


CustomExecutionHandler: TypeAlias = Callable[
    [ExecutionEvent, ExecutionContext],
    Awaitable[CustomExecutionReturn],
]
