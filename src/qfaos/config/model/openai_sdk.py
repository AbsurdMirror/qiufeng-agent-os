from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from src.domain.doc_decorators import qfaos_doc

@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkClientConfig",
    title="Config.model.openai_sdk.OpenaiSdkClientConfig",
    group="配置类",
    order=50,
    summary="OpenAI SDK 通用客户端的默认生成配置。",
)
class OpenaiSdkClientConfig(BaseModel):
    """OpenAI SDK 通用客户端默认生成配置。"""
    temperature: Annotated[float, Field(default=0.0, description="采样温度")] = 0.0
    top_p: Annotated[float, Field(default=1.0, description="Top-p 采样参数")] = 1.0
    max_tokens: Annotated[int, Field(default=4096, description="单次请求最大输出 Token 数")] = 4096
    max_retries: Annotated[int, Field(default=3, description="请求失败时的最大重试次数")] = 3
    max_context_tokens: Annotated[int | None, Field(default=None, description="上下文窗口大小限制")] = None
    reserved_output_tokens: Annotated[int, Field(default=4096, description="预留输出 Token 数")] = 4096
    trim_ratio: Annotated[float, Field(default=0.75, description="上下文裁剪比例")] = 0.75

@qfaos_doc.config(
    id="Config.model.openai_sdk.Client",
    title="Config.model.openai_sdk.Client",
    group="配置类",
    order=51,
    summary="OpenAI SDK 通用客户端配置。",
)
class Client(BaseModel):
    """OpenAI SDK 通用客户端配置模型。"""
    model_name: Annotated[str, Field(description="OpenAI 模型名称，例如 gpt-4o")]
    api_key: Annotated[str, Field(description="OpenAI API Key")]
    base_url: Annotated[str | None, Field(default=None, description="OpenAI Base URL")] = None
    organization: Annotated[str | None, Field(default=None, description="OpenAI Organization ID")] = None
    project: Annotated[str | None, Field(default=None, description="OpenAI Project ID")] = None
    cfg: Annotated[
        OpenaiSdkClientConfig,
        Field(default_factory=OpenaiSdkClientConfig, description="默认生成配置"),
    ] = Field(default_factory=OpenaiSdkClientConfig)


@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkDeepseekThinkingConfig",
    title="Config.model.openai_sdk.OpenaiSdkDeepseekThinkingConfig",
    group="配置类",
    order=52,
    summary="DeepSeek thinking 专属配置。",
)
class OpenaiSdkDeepseekThinkingConfig(BaseModel):
    """DeepSeek thinking 模式专属配置模型。"""
    type: Annotated[
        Literal["enabled", "disabled"],
        Field(default="enabled", description="是否启用 thinking 模式"),
    ] = "enabled"
    reasoning_effort: Annotated[
        Literal["low", "medium", "high", "max", "xhigh"] | None,
        Field(default=None, description="thinking 模式下的推理强度"),
    ] = None


@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkDeepseekNamedFunctionConfig",
    title="Config.model.openai_sdk.OpenaiSdkDeepseekNamedFunctionConfig",
    group="配置类",
    order=53,
    summary="指定调用某个工具函数时的配置。",
)
class OpenaiSdkDeepseekNamedFunctionConfig(BaseModel):
    """DeepSeek 指定工具函数名称配置模型。"""
    name: Annotated[str, Field(description="指定调用的工具函数名称")]


@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkDeepseekNamedToolChoiceConfig",
    title="Config.model.openai_sdk.OpenaiSdkDeepseekNamedToolChoiceConfig",
    group="配置类",
    order=54,
    summary="DeepSeek 命名工具选择配置。",
)
class OpenaiSdkDeepseekNamedToolChoiceConfig(BaseModel):
    """DeepSeek 命名工具选择配置模型。"""
    type: Annotated[
        Literal["function"],
        Field(default="function", description="固定为 function，表示按函数名选择工具"),
    ] = "function"
    function: Annotated[
        OpenaiSdkDeepseekNamedFunctionConfig,
        Field(description="被指定调用的工具函数配置"),
    ]


@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkDeepseekConfig",
    title="Config.model.openai_sdk.OpenaiSdkDeepseekConfig",
    group="配置类",
    order=55,
    summary="DeepSeek 专属生成配置。",
)
class OpenaiSdkDeepseekConfig(BaseModel):
    """DeepSeek 专属生成配置模型。"""
    temperature: Annotated[float, Field(default=1.0, ge=0.0, le=2.0, description="采样温度")] = 1.0
    top_p: Annotated[float, Field(default=1.0, ge=0.0, le=1.0, description="Top-p 采样参数")] = 1.0
    max_tokens: Annotated[int, Field(default=4096, gt=0, description="单次请求最大输出 Token 数")] = 4096
    max_retries: Annotated[int, Field(default=3, ge=0, description="请求失败时的最大重试次数")] = 3
    max_context_tokens: Annotated[int | None, Field(default=None, description="上下文窗口大小限制")] = None
    reserved_output_tokens: Annotated[int, Field(default=4096, description="预留输出 Token 数")] = 4096
    trim_ratio: Annotated[float, Field(default=0.75, description="上下文裁剪比例")] = 0.75
    thinking: Annotated[
        OpenaiSdkDeepseekThinkingConfig | None,
        Field(default=None, description="DeepSeek thinking 扩展配置"),
    ] = None
    frequency_penalty: Annotated[float | None, Field(default=None, ge=-2.0, le=2.0, description="频率惩罚系数")] = None
    presence_penalty: Annotated[float | None, Field(default=None, ge=-2.0, le=2.0, description="存在惩罚系数")] = None
    response_format_type: Annotated[
        Literal["text", "json_object"] | None,
        Field(default=None, description="响应格式类型"),
    ] = None
    stop: Annotated[
        str | list[str] | None,
        Field(default=None, description="停止词或停止词列表"),
    ] = None
    tool_choice: Annotated[
        Literal["none", "auto", "required"] | OpenaiSdkDeepseekNamedToolChoiceConfig | None,
        Field(default=None, description="工具调用策略"),
    ] = None
    logprobs: Annotated[bool | None, Field(default=None, description="是否返回 token 级对数概率")] = None
    top_logprobs: Annotated[int | None, Field(default=None, ge=0, le=20, description="返回前 N 个 token 对数概率")] = None

    @model_validator(mode="after")
    def validate_top_logprobs_dependency(self) -> "OpenaiSdkDeepseekConfig":
        if self.top_logprobs is not None and self.logprobs is not True:
            raise ValueError("top_logprobs requires logprobs=True")
        return self


@qfaos_doc.config(
    id="Config.model.openai_sdk.DeepSeekClient",
    title="Config.model.openai_sdk.DeepSeekClient",
    group="配置类",
    order=56,
    summary="DeepSeek 客户端配置。",
)
class DeepSeekClient(BaseModel):
    """DeepSeek 客户端配置模型。"""
    model_name: Annotated[str, Field(description="DeepSeek 模型名称，例如 deepseek-v4-flash")]
    api_key: Annotated[str, Field(description="DeepSeek API Key")]
    base_url: Annotated[str, Field(default="https://api.deepseek.com", description="DeepSeek Base URL")] = "https://api.deepseek.com"
    cfg: Annotated[
        OpenaiSdkDeepseekConfig,
        Field(default_factory=OpenaiSdkDeepseekConfig, description="默认生成配置"),
    ] = Field(default_factory=OpenaiSdkDeepseekConfig)


@qfaos_doc.config(
    id="Config.model.openai_sdk.OpenaiSdkMinimaxConfig",
    title="Config.model.openai_sdk.OpenaiSdkMinimaxConfig",
    group="配置类",
    order=57,
    summary="MiniMax OpenAI SDK 客户端的默认生成配置。",
)
class OpenaiSdkMinimaxConfig(BaseModel):
    """MiniMax OpenAI SDK 默认生成配置模型。"""
    temperature: Annotated[float, Field(default=1.0, ge=0.0, le=1.0, description="采样温度 (0, 1]")] = 1.0
    top_p: Annotated[float, Field(default=0.95, ge=0.0, le=1.0, description="Top-p 采样参数 (0, 1]")] = 0.95
    max_tokens: Annotated[int, Field(default=4096, description="单次请求最大输出 Token 数")] = 4096
    max_retries: Annotated[int, Field(default=3, description="请求失败时的最大重试次数")] = 3
    reasoning_split: Annotated[
        bool,
        Field(default=True, description="是否将思考过程与最终答案剥离（MiniMax 特有参数）"),
    ] = True


@qfaos_doc.config(
    id="Config.model.openai_sdk.MiniMaxClient",
    title="Config.model.openai_sdk.MiniMaxClient",
    group="配置类",
    order=58,
    summary="MiniMax OpenAI SDK 客户端配置。",
)
class MiniMaxClient(BaseModel):
    """MiniMax OpenAI SDK 客户端配置模型。"""
    model_name: Annotated[str, Field(description="MiniMax 模型名称，例如 MiniMax-M2.7")]
    api_key: Annotated[str, Field(description="MiniMax API Key")]
    base_url: Annotated[str, Field(default="https://api.minimaxi.com/v1", description="MiniMax Base URL")] = "https://api.minimaxi.com/v1"
    cfg: Annotated[
        OpenaiSdkMinimaxConfig,
        Field(default_factory=OpenaiSdkMinimaxConfig, description="默认生成配置"),
    ] = Field(default_factory=OpenaiSdkMinimaxConfig)
