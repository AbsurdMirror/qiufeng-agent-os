"""
编排引擎层 (Orchestration Engine) 模块入口。

P0.5 T2 阶段：内部已重组至子目录，本文件只从新路径聚合导出。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from .bootstrap import initialize
    from .core.hub import OrchestrationHub
    from .context.execution_context import ExecutionContext, SessionExecutionContext
    from .context.hub_execution_context import HubExecutionContext
    from .context.runtime_context import RuntimeContext
    from .context.state_context_manager import StateContextManager
    from .exports import OrchestrationEngineExports
    from src.domain.capabilities import (
        CapabilityDescription,
        CapabilityRequest,
        CapabilityResult,
    )

__all__ = [
    "CapabilityDescription",
    "CapabilityRequest",
    "CapabilityResult",
    "ExecutionContext",
    "HubExecutionContext",
    "OrchestrationHub",
    "RuntimeContext",
    "OrchestrationEngineExports",
    "SessionExecutionContext",
    "StateContextManager",
    "initialize",
]


_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "CapabilityDescription": ("src.domain.capabilities", "CapabilityDescription"),
    "CapabilityRequest": ("src.domain.capabilities", "CapabilityRequest"),
    "CapabilityResult": ("src.domain.capabilities", "CapabilityResult"),
    "ExecutionContext": ("src.orchestration_engine.context.execution_context", "ExecutionContext"),
    "HubExecutionContext": ("src.orchestration_engine.context.hub_execution_context", "HubExecutionContext"),
    "OrchestrationHub": ("src.orchestration_engine.core.hub", "OrchestrationHub"),
    "RuntimeContext": ("src.orchestration_engine.context.runtime_context", "RuntimeContext"),
    "OrchestrationEngineExports": ("src.orchestration_engine.exports", "OrchestrationEngineExports"),
    "SessionExecutionContext": ("src.orchestration_engine.context.execution_context", "SessionExecutionContext"),
    "StateContextManager": ("src.orchestration_engine.context.state_context_manager", "StateContextManager"),
    "initialize": ("src.orchestration_engine.bootstrap", "initialize"),
}


def __getattr__(name: str) -> object:
    import importlib

    target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module 'src.orchestration_engine' has no attribute {name!r}")
    module_name, attr_name = target
    module = importlib.import_module(module_name)
    return cast(object, getattr(module, attr_name))
