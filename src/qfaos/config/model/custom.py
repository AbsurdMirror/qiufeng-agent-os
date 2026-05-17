from typing import Annotated
from pydantic import BaseModel, Field

class Custom(BaseModel):
    model_name: Annotated[str, Field(description="自定义模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="Custom API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="Custom Base URL"),
    ] = "https://api.minimax.chat/v1"
