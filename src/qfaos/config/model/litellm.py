from typing import Annotated

from pydantic import BaseModel, Field


class LitellmMinimaxConfig(BaseModel):
    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 4096
    max_retries: int = 3

class MiniMax(BaseModel):
    model_name: Annotated[str, Field(description="MiniMax 模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="MiniMax API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="MiniMax Base URL"),
    ] = "https://api.minimax.chat/v1"
    cfg: LitellmMinimaxConfig = Field(default_factory=LitellmMinimaxConfig)

class LitellmCustomConfig(BaseModel):
    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 4096
    max_retries: int = 3

class Custom(BaseModel):
    model_name: Annotated[str, Field(description="自定义模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="Custom API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="Custom Base URL"),
    ] = "https://api.minimax.chat/v1"
    max_tokens: Annotated[int, Field(default=204800, description="上下文窗口大小")] = 204800
    input_cost_per_token: Annotated[float, Field(default=0.0, description="输入 Token 成本")] = 0.0
    output_cost_per_token: Annotated[float, Field(default=0.0, description="输出 Token 成本")] = 0.0
    cfg: LitellmCustomConfig = Field(default_factory=LitellmCustomConfig)
