from typing import Annotated

from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc
from . import litellm
from . import openai_sdk

@qfaos_doc.config(
    id="Config.model.LitellmProvider",
    title="Config.model.LitellmProvider",
    group="配置类",
    order=30,
    summary="LiteLLM 模型提供商配置。",
)
class LitellmProvider(BaseModel):
    """LiteLLM 模型提供商配置"""
    clients: Annotated[
        list[litellm.MiniMax | litellm.Custom],
        Field(description="LiteLLM provider 下可用的客户端列表"),
    ]

@qfaos_doc.config(
    id="Config.model.OpenaiSdkProvider",
    title="Config.model.OpenaiSdkProvider",
    group="配置类",
    order=31,
    summary="OpenAI SDK 模型提供商配置。",
)
class OpenaiSdkProvider(BaseModel):
    """OpenAI SDK 模型提供商配置"""
    clients: Annotated[
        list[openai_sdk.Client | openai_sdk.DeepSeekClient],
        Field(description="OpenAI SDK provider 下可用的客户端列表"),
    ]


@qfaos_doc.config(
    id="Config.model.ModelRepairConfig",
    title="ModelRepairConfig",
    group="配置类",
    order=32,
    summary="模型出错自动修复配置。",
)


ModelConfig = (
    litellm.LitellmMinimaxConfig
    | litellm.LitellmCustomConfig
    | openai_sdk.OpenaiSdkClientConfig
    | openai_sdk.OpenaiSdkDeepseekConfig
)

__all__ = [
    "litellm",
    "openai_sdk",
    "LitellmProvider",
    "OpenaiSdkProvider",
    "ModelConfig",
]
