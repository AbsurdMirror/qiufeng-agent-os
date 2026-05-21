from pydantic import BaseModel
from . import litellm
from . import openai_sdk

class LitellmProvider(BaseModel):
    """LiteLLM 模型提供商配置"""
    clients: list[litellm.MiniMax | litellm.Custom]

class OpenaiSdkProvider(BaseModel):
    """OpenAI SDK 模型提供商配置"""
    clients: list[openai_sdk.Client | openai_sdk.DeepSeekClient]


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
