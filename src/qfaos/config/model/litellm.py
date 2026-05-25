from typing import Annotated

from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc

@qfaos_doc.config(
    id="Config.model.litellm.LitellmMinimaxConfig",
    title="Config.model.litellm.LitellmMinimaxConfig",
    group="配置类",
    order=40,
    summary="MiniMax LiteLLM 客户端的默认生成配置。",
)
class LitellmMinimaxConfig(BaseModel):
    """MiniMax LiteLLM 默认生成配置。"""
    temperature: Annotated[float, Field(default=0.0, description="采样温度")] = 0.0
    top_p: Annotated[float, Field(default=1.0, description="Top-p 采样参数")] = 1.0
    max_tokens: Annotated[int, Field(default=4096, description="单次请求最大输出 Token 数")] = 4096
    max_retries: Annotated[int, Field(default=3, description="请求失败时的最大重试次数")] = 3
    reasoning_split: Annotated[
        bool,
        Field(default=True, description="是否将思考过程与最终答案剥离（MiniMax 特有参数）"),
    ] = True

@qfaos_doc.config(
    id="Config.model.litellm.MiniMax",
    title="Config.model.litellm.MiniMax",
    group="配置类",
    order=41,
    summary="LiteLLM MiniMax 客户端配置。",
)
class MiniMax(BaseModel):
    """LiteLLM MiniMax 客户端配置模型。"""
    model_name: Annotated[str, Field(description="MiniMax 模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="MiniMax API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="MiniMax Base URL"),
    ] = "https://api.minimax.chat/v1"
    cfg: Annotated[
        LitellmMinimaxConfig,
        Field(default_factory=LitellmMinimaxConfig, description="默认生成配置"),
    ] = Field(default_factory=LitellmMinimaxConfig)

@qfaos_doc.config(
    id="Config.model.litellm.LitellmCustomConfig",
    title="Config.model.litellm.LitellmCustomConfig",
    group="配置类",
    order=42,
    summary="自定义 LiteLLM 客户端的默认生成配置。",
)
class LitellmCustomConfig(BaseModel):
    """自定义 LiteLLM 默认生成配置。"""
    temperature: Annotated[float, Field(default=0.0, description="采样温度")] = 0.0
    top_p: Annotated[float, Field(default=1.0, description="Top-p 采样参数")] = 1.0
    max_tokens: Annotated[int, Field(default=4096, description="单次请求最大输出 Token 数")] = 4096
    max_retries: Annotated[int, Field(default=3, description="请求失败时的最大重试次数")] = 3

@qfaos_doc.config(
    id="Config.model.litellm.Custom",
    title="Config.model.litellm.Custom",
    group="配置类",
    order=43,
    summary="自定义 LiteLLM 客户端配置。",
)
class Custom(BaseModel):
    """自定义 LiteLLM 客户端配置模型。"""
    model_name: Annotated[str, Field(description="自定义模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="Custom API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="Custom Base URL"),
    ] = "https://api.minimax.chat/v1"
    max_tokens: Annotated[int, Field(default=204800, description="上下文窗口大小")] = 204800
    input_cost_per_token: Annotated[float, Field(default=0.0, description="输入 Token 成本")] = 0.0
    output_cost_per_token: Annotated[float, Field(default=0.0, description="输出 Token 成本")] = 0.0
    cfg: Annotated[
        LitellmCustomConfig,
        Field(default_factory=LitellmCustomConfig, description="默认生成配置"),
    ] = Field(default_factory=LitellmCustomConfig)
