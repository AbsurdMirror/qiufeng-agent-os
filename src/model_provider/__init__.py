"""
模型抽象层 (Model Provider) 模块入口。

设计意图：
作为该层对外的唯一暴露点（Facade Pattern，外观模式），统一导出内部的模型契约、初始化引导函数以及特定的模型适配器（如 LiteLLM 和 MiniMax）。
外部模块只需要通过 `from src.model_provider import ...` 即可使用，无需感知内部文件结构的划分。

初学者提示：
这里的 `__all__` 列表非常重要，它不仅告诉 Python 当执行 `from ... import *` 时该导出什么，
更像是这个模块的"目录"，清晰地展示了本模块对外提供的所有公开 API。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from .bootstrap import initialize
    from .contracts import ModelProvider, RawModelProviderClient
    from .core.output_parser import (
        ModelOutputParser,
        SchemaValidationError,
        ToolCallValidationError,
    )
    from .exports import ModelProviderExports
    from .litellm.litellm_adapter import (
        LiteLLMAdapter,
        LiteLLMRuntimeState,
        probe_litellm_runtime,
    )
    from .litellm.minimax import MiniMaxModelProviderClient, MiniMaxRuntimeState
    from .litellm.router import LiteLLMModelProvider
    from .openai_sdk.provider import OpenaiSDKModelProvider
    from src.domain.models import (
        AssistantMessage,
        ModelRequest,
        ModelResponse,
        ModelUsage,
        SystemMessage,
        ToolCallRequest,
        ToolResultMessage,
        UserMessage,
    )

__all__ = [
    "LiteLLMRuntimeState",
    "ModelProviderExports",
    "ModelRequest",
    "ModelResponse",
    "ModelUsage",
    "AssistantMessage",
    "MiniMaxModelProviderClient",
    "MiniMaxRuntimeState",
    "SchemaValidationError",
    "SystemMessage",
    "ToolCallRequest",
    "ToolCallValidationError",
    "ToolResultMessage",
    "UserMessage",
    "initialize",
    "probe_litellm_runtime",
    "LiteLLMModelProvider",
    "OpenaiSDKModelProvider",
    "ModelProvider",
    "RawModelProviderClient",
    "ModelOutputParser",
    "LiteLLMAdapter",
]


_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "LiteLLMRuntimeState": ("src.model_provider.litellm.litellm_adapter", "LiteLLMRuntimeState"),
    "ModelProviderExports": ("src.model_provider.exports", "ModelProviderExports"),
    "ModelRequest": ("src.domain.models", "ModelRequest"),
    "ModelResponse": ("src.domain.models", "ModelResponse"),
    "ModelUsage": ("src.domain.models", "ModelUsage"),
    "AssistantMessage": ("src.domain.models", "AssistantMessage"),
    "MiniMaxModelProviderClient": ("src.model_provider.litellm.minimax", "MiniMaxModelProviderClient"),
    "MiniMaxRuntimeState": ("src.model_provider.litellm.minimax", "MiniMaxRuntimeState"),
    "SchemaValidationError": ("src.model_provider.core.output_parser", "SchemaValidationError"),
    "SystemMessage": ("src.domain.models", "SystemMessage"),
    "ToolCallRequest": ("src.domain.models", "ToolCallRequest"),
    "ToolCallValidationError": ("src.model_provider.core.output_parser", "ToolCallValidationError"),
    "ToolResultMessage": ("src.domain.models", "ToolResultMessage"),
    "UserMessage": ("src.domain.models", "UserMessage"),
    "initialize": ("src.model_provider.bootstrap", "initialize"),
    "probe_litellm_runtime": ("src.model_provider.litellm.litellm_adapter", "probe_litellm_runtime"),
    "LiteLLMModelProvider": ("src.model_provider.litellm.router", "LiteLLMModelProvider"),
    "OpenaiSDKModelProvider": ("src.model_provider.openai_sdk.provider", "OpenaiSDKModelProvider"),
    "ModelProvider": ("src.model_provider.contracts", "ModelProvider"),
    "RawModelProviderClient": ("src.model_provider.contracts", "RawModelProviderClient"),
    "ModelOutputParser": ("src.model_provider.core.output_parser", "ModelOutputParser"),
    "LiteLLMAdapter": ("src.model_provider.litellm.litellm_adapter", "LiteLLMAdapter"),
}


def __getattr__(name: str) -> object:
    import importlib

    target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module 'src.model_provider' has no attribute {name!r}")
    module_name, attr_name = target
    module = importlib.import_module(module_name)
    return cast(object, getattr(module, attr_name))
