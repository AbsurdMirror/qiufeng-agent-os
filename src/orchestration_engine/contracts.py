from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeAlias

from src.domain.orchestration import ExecutionEvent
from src.orchestration_engine.context.execution_context import ExecutionContext


CustomExecutionHandler: TypeAlias = Callable[[ExecutionEvent, ExecutionContext], Awaitable[None]]
