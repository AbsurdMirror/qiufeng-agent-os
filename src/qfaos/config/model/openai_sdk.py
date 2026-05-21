from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

class OpenaiSdkClientConfig(BaseModel):
    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 4096
    max_retries: int = 3
    max_context_tokens: Annotated[int | None, Field(default=None, description="上下文窗口大小限制")] = None
    reserved_output_tokens: Annotated[int, Field(default=4096, description="预留输出 Token 数")] = 4096
    trim_ratio: Annotated[float, Field(default=0.75, description="上下文裁剪比例")] = 0.75

class Client(BaseModel):
    model_name: Annotated[str, Field(description="OpenAI 模型名称，例如 gpt-4o")]
    api_key: Annotated[str, Field(description="OpenAI API Key")]
    base_url: Annotated[str | None, Field(default=None, description="OpenAI Base URL")] = None
    organization: Annotated[str | None, Field(default=None, description="OpenAI Organization ID")] = None
    project: Annotated[str | None, Field(default=None, description="OpenAI Project ID")] = None
    cfg: OpenaiSdkClientConfig = Field(default_factory=OpenaiSdkClientConfig)


class OpenaiSdkDeepseekThinkingConfig(BaseModel):
    type: Literal["enabled", "disabled"] = "enabled"
    reasoning_effort: Literal["low", "medium", "high", "max", "xhigh"] | None = None


class OpenaiSdkDeepseekNamedFunctionConfig(BaseModel):
    name: Annotated[str, Field(description="指定调用的工具函数名称")]


class OpenaiSdkDeepseekNamedToolChoiceConfig(BaseModel):
    type: Literal["function"] = "function"
    function: OpenaiSdkDeepseekNamedFunctionConfig


class OpenaiSdkDeepseekConfig(BaseModel):
    temperature: Annotated[float, Field(default=1.0, ge=0.0, le=2.0)] = 1.0
    top_p: Annotated[float, Field(default=1.0, ge=0.0, le=1.0)] = 1.0
    max_tokens: Annotated[int, Field(default=4096, gt=0)] = 4096
    max_retries: Annotated[int, Field(default=3, ge=0)] = 3
    max_context_tokens: Annotated[int | None, Field(default=None, description="上下文窗口大小限制")] = None
    reserved_output_tokens: Annotated[int, Field(default=4096, description="预留输出 Token 数")] = 4096
    trim_ratio: Annotated[float, Field(default=0.75, description="上下文裁剪比例")] = 0.75
    thinking: OpenaiSdkDeepseekThinkingConfig | None = None
    frequency_penalty: Annotated[float | None, Field(default=None, ge=-2.0, le=2.0)] = None
    presence_penalty: Annotated[float | None, Field(default=None, ge=-2.0, le=2.0)] = None
    response_format_type: Literal["text", "json_object"] | None = None
    stop: str | list[str] | None = None
    tool_choice: Literal["none", "auto", "required"] | OpenaiSdkDeepseekNamedToolChoiceConfig | None = None
    logprobs: bool | None = None
    top_logprobs: Annotated[int | None, Field(default=None, ge=0, le=20)] = None

    @model_validator(mode="after")
    def validate_top_logprobs_dependency(self) -> "OpenaiSdkDeepseekConfig":
        if self.top_logprobs is not None and self.logprobs is not True:
            raise ValueError("top_logprobs requires logprobs=True")
        return self


class DeepSeekClient(BaseModel):
    model_name: Annotated[str, Field(description="DeepSeek 模型名称，例如 deepseek-v4-flash")]
    api_key: Annotated[str, Field(description="DeepSeek API Key")]
    base_url: Annotated[str, Field(default="https://api.deepseek.com", description="DeepSeek Base URL")] = "https://api.deepseek.com"
    cfg: OpenaiSdkDeepseekConfig = Field(default_factory=OpenaiSdkDeepseekConfig)
