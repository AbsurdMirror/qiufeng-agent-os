from enum import Enum
from typing import Annotated
from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc

class SecurityPolicy(str, Enum):
    """安全原语策略决策枚举"""
    Allow = "allow"
    Deny = "deny"
    AskTicket = "ask_ticket"

@qfaos_doc.config(
    id="Config.tools.Pytool",
    title="Config.tools.Pytool",
    group="配置类",
    order=80,
    summary="内置 PyTool 功能开关配置。",
)
class Pytool(BaseModel):
    """内置 Python 工具功能开关配置模型。"""
    enable: Annotated[
        bool,
        Field(default=False, description="是否启用全部内置工具（如浏览器工具等）"),
    ] = False
