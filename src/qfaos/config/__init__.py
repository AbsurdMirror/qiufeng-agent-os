from typing import Annotated

from pydantic import Field

from . import channel
from . import model
from . import memory
from . import observability
from . import tools
from src.domain.doc_decorators import qfaos_doc

from .channel import Channel
from .memory import Memory


@qfaos_doc.config(
    id="QFAConfig",
    title="QFAConfig",
    group="配置类",
    order=10,
    summary="QFAOS 的总配置入口，负责聚合渠道、模型、记忆、观测与工具配置。",
    root_export=True,
    root_export_name="QFAConfig",
)
class QFAConfig:
    """QFAOS 的总配置入口类。"""
    _channel: channel.Feishu | channel.HTTP | channel.CLI | channel.Python
    _model: model.LitellmProvider | model.OpenaiSdkProvider
    _memory: memory.Memory
    _observability: observability.Jsonl
    _tools: tools.Pytool
    
    def __init__(
        self,
        channel: Annotated[
            channel.Feishu | channel.HTTP | channel.CLI | channel.Python,
            Field(description="渠道配置对象，决定消息从哪里进入 QFAOS"),
        ],
        model: Annotated[
            model.LitellmProvider | model.OpenaiSdkProvider,
            Field(description="模型提供商配置，决定默认模型路由与运行时模型配置"),
        ],
        memory: Annotated[
            memory.Memory,
            Field(description="记忆后端与上下文加载策略配置"),
        ],
        observability: Annotated[
            observability.Jsonl,
            Field(description="可观测性配置，当前为 JSONL 日志输出"),
        ],
        tools: Annotated[
            tools.Pytool,
            Field(description="内置工具总开关配置"),
        ],
    ):
        self._channel = channel
        self._model = model
        self._memory = memory
        self._observability = observability
        self._tools = tools

    @property
    def channel(self) -> channel.Feishu | channel.HTTP | channel.CLI | channel.Python:
        return self._channel
    
    @property
    def model(self) -> model.LitellmProvider | model.OpenaiSdkProvider:
        return self._model

    @property
    def memory(self) -> memory.Memory:
        return self._memory
    
    @property
    def observability(self) -> observability.Jsonl:
        return self._observability
    
    @property
    def tools(self) -> tools.Pytool:
        return self._tools


__all__ = [
    "channel",
    "model",
    "memory",
    "observability",
    "tools",
    "Channel",
    "Memory",
    "QFAConfig"
]
