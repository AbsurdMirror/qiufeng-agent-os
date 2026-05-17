from enum import Enum
from typing import Annotated, Self
from pydantic import BaseModel, Field, field_validator, model_validator
from ...errors import QFAInvalidConfigError

class ModeType(str, Enum):
    """飞书渠道运行模式"""
    LongConnection = "long_connection"
    Webhook = "webhook"

class Feishu(BaseModel):
    app_id: Annotated[str, Field(description="飞书 App ID")]
    app_secret: Annotated[str, Field(description="飞书 App Secret")]
    mode: Annotated[
        ModeType,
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

    @field_validator("verify_token", "encrypt_key", mode="before")
    @classmethod
    def _normalize_empty(cls, value: str | None) -> str | None:
        if value == "":
            return None
        return value

    @model_validator(mode="after")
    def validate_mode_requirements(self) -> Self:
        """
        针对飞书运行模式进行业务逻辑校验。
        例如：当模式为 Webhook 时，必须提供校验 Token 和加密 Key。
        """
        if self.mode == ModeType.Webhook:
            if not self.verify_token:
                raise QFAInvalidConfigError("当飞书运行在 Webhook 模式时，必须提供 verify_token")
            if not self.encrypt_key:
                raise QFAInvalidConfigError("当飞书运行在 Webhook 模式时，必须提供 encrypt_key")
        return self
