from enum import Enum
from typing import Annotated
from pydantic import BaseModel, Field

class SecurityPolicy(str, Enum):
    """安全原语策略决策枚举"""
    Allow = "allow"
    Deny = "deny"
    AskTicket = "ask_ticket"

class Pytool(BaseModel):
    enable: Annotated[
        bool,
        Field(default=False, description="是否启用全部内置工具（如浏览器工具等）"),
    ] = False
