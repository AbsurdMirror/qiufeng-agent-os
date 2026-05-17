from enum import Enum
from .feishu import Feishu
from .cli import CLI
from . import feishu
from . import cli

class Event(str, Enum):
    """事件类型枚举"""
    TextMessage = "text_message"
    ImageMessage = "image_message"

class Channel(str, Enum):
    """渠道类型枚举"""
    Feishu = "feishu"
    CLI = "cli"

__all__ = [
    "Feishu",
    "CLI",
    "feishu",
    "cli",
    "Event"
]
