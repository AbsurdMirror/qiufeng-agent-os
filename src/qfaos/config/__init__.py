from . import channel
from . import model
from . import memory
from . import observability
from . import tools

from .channel import Channel
from .memory import Memory

class QFAConfig:
    _channel: channel.Feishu | channel.HTTP | channel.CLI
    _model: model.LitellmProvider | model.OpenaiSdkProvider
    _memory: memory.Memory
    _observability: observability.Jsonl
    _tools: tools.Pytool
    
    def __init__(
        self, 
        channel: channel.Feishu | channel.HTTP | channel.CLI,
        model: model.LitellmProvider | model.OpenaiSdkProvider,
        memory: memory.Memory,
        observability: observability.Jsonl,
        tools: tools.Pytool
    ):
        self._channel = channel
        self._model = model
        self._memory = memory
        self._observability = observability
        self._tools = tools

    @property
    def channel(self) -> channel.Feishu | channel.HTTP | channel.CLI:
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
