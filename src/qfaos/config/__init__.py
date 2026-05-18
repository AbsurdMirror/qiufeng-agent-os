from . import channel
from . import model
from . import memory
from . import observability
from . import tools

from .model import Model
from .channel import Channel
from .memory import Memory

class QFAConfig:
    _channel: channel.Feishu | channel.HTTP | channel.CLI
    _models: list[model.MiniMax | model.Custom]
    _memory: memory.Memory
    _observability: observability.Jsonl
    _tools: tools.Pytool
    
    def __init__(
        self, 
        channel: channel.Feishu | channel.HTTP | channel.CLI,
        models: list[model.MiniMax | model.Custom],
        memory: memory.Memory,
        observability: observability.Jsonl,
        tools: tools.Pytool
    ):
        self._channel = channel
        self._models = models
        self._memory = memory
        self._observability = observability
        self._tools = tools

    @property
    def channel(self) -> channel.Feishu | channel.HTTP | channel.CLI:
        return self._channel
    
    @property
    def models(self) -> list[model.MiniMax | model.Custom]:
        return self._models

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
    "Model",
    "Channel",
    "Memory",
    "QFAConfig"
]
