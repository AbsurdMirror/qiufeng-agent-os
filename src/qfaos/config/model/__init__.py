from .minimax import MiniMax
from .custom import Custom
from . import minimax
from . import custom
from enum import Enum

class Model(str, Enum):
    """模型类型枚举"""
    MiniMax = "minimax"
    Custom = "custom"

__all__ = [
    "MiniMax",
    "Custom",
    "minimax",
    "custom",
]
