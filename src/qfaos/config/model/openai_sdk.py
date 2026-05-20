from typing import Annotated
from pydantic import BaseModel, Field

class Client(BaseModel):
    model_name: Annotated[str, Field(description="OpenAI 模型名称，例如 gpt-4o")]
    api_key: Annotated[str, Field(description="OpenAI API Key")]
    base_url: Annotated[str | None, Field(default=None, description="OpenAI Base URL")] = None
    organization: Annotated[str | None, Field(default=None, description="OpenAI Organization ID")] = None
    project: Annotated[str | None, Field(default=None, description="OpenAI Project ID")] = None
    max_context_tokens: Annotated[int | None, Field(default=None, description="上下文窗口大小限制")] = None
    reserved_output_tokens: Annotated[int, Field(default=4096, description="预留输出 Token 数")] = 4096
    trim_ratio: Annotated[float, Field(default=0.75, description="上下文裁剪比例")] = 0.75
