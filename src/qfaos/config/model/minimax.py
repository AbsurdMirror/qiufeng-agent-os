from typing import Annotated
from pydantic import BaseModel, Field

class MiniMax(BaseModel):
    model_name: Annotated[str, Field(description="MiniMax 模型名称，例如 MiniMax-Text-01")]
    api_key: Annotated[str, Field(description="MiniMax API Key")]
    base_url: Annotated[
        str,
        Field(default="https://api.minimax.chat/v1", description="MiniMax Base URL"),
    ] = "https://api.minimax.chat/v1"
