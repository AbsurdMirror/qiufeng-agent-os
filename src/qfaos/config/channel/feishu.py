from enum import Enum
from typing import Annotated
from pydantic import BaseModel, Field, field_validator

class Mode(str, Enum):
    """飞书渠道运行模式"""
    LongConnection = "long_connection"
    Webhook = "webhook"

class Feishu(BaseModel):
    app_id: Annotated[str, Field(description="飞书 App ID")]
    app_secret: Annotated[str, Field(description="飞书 App Secret")]
    mode: Annotated[
        Mode,
        Field(description="飞书运行模式：long_connection 或 webhook"),
    ]
    verify_token: Annotated[
        str | None,
        Field(default=None, description="Webhook 校验 token；长连接模式下允许为空"),
    ] = None
    encrypt_key: Annotated[
        str | None,
        Field(default=None, description="Webhook 加密 key；长连接模式下允许为空"),
    ] = None
    @field_validator("verify_token", "encrypt_key")
    @classmethod
    def _normalize_empty(cls, value: str | None) -> str | None:
        if value == "":
            return None
        return value