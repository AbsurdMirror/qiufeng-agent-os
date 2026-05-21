from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .orchestration import ExecutionEvent, ModelExecutionOutput, ToolExecutionResult

__all__ = [
    "ExecutionEvent",
    "ModelExecutionOutput",
    "ToolExecutionResult",
]


def __getattr__(name: str) -> object:
    if name in {"ExecutionEvent", "ModelExecutionOutput", "ToolExecutionResult"}:
        from .orchestration import ExecutionEvent, ModelExecutionOutput, ToolExecutionResult

        exports: dict[str, object] = {
            "ExecutionEvent": ExecutionEvent,
            "ModelExecutionOutput": ModelExecutionOutput,
            "ToolExecutionResult": ToolExecutionResult,
        }
        return exports[name]
    raise AttributeError(f"module 'src.domain' has no attribute {name!r}")
