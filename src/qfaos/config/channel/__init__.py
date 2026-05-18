from enum import Enum
from .feishu import Feishu
from .http import HTTP
from .cli import CLI
from . import feishu
from . import http
from . import cli

class Event(str, Enum):
    """事件类型枚举"""
    TextMessage = "text_message"
    ImageMessage = "image_message"

class Channel(str, Enum):
    """渠道类型枚举"""
    Feishu = "feishu"
    HTTP = "http"
    CLI = "cli"

__all__ = [
    "Feishu",
    "HTTP",
    "CLI",
    "feishu",
    "http",
    "cli",
    "Channel",
    "Event"
]
