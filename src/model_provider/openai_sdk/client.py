from typing import override
from dataclasses import dataclass, field
from openai import OpenAI
from src.model_provider.contracts import RawModelProviderClient
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.models import ModelRequest

from src.model_provider.openai_sdk.adapter import OpenAIAdapter

@dataclass
class OpenAIModelClient(RawModelProviderClient):
    """
    OpenAI SDK 专用客户端实现。
    封装了官方 OpenAI Python SDK，并遵循 RawModelProviderClient 协议。
    """
    provider_id: str
    api_key: str
    base_url: str | None = None
    organization: str | None = None
    project: str | None = None
    
    # 上下文预算相关配置
    max_context_tokens: int | None = None
    reserved_output_tokens: int = 4096
    trim_ratio: float = 0.75

    # 内部持有的 OpenAI 实例
    _client: OpenAI = field(init=False)
    
    # 协议要求的字段
    _observability: ObservabilityHubExports = field(init=False)
    _adapter: OpenAIAdapter | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        self._client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            organization=self.organization,
            project=self.project,
        )

    @override
    def set_adapter(self, adapter: object | None) -> None:
        if adapter is None:
            self._adapter = None
            return
            
        from src.model_provider.openai_sdk.adapter import OpenAIAdapter
        if not isinstance(adapter, OpenAIAdapter):
            raise TypeError(f"OpenAIModelClient requires OpenAIAdapter, got {type(adapter)}")
        self._adapter = adapter

    @override
    def completion(self, request: ModelRequest) -> object:
        """
        调用 OpenAI SDK 发起请求。
        """
        if not isinstance(self._adapter, OpenAIAdapter):
            raise TypeError("OpenAIModelClient requires an OpenAIAdapter")
            
        # 获取消息列表
        # DeepSeek 等 OpenAI 兼容模型会在 assistant 历史消息中要求保留
        # provider 扩展字段（如 reasoning_content），因此这里使用宽类型透传。
        messages = self._adapter.build_provider_messages(request)
        
        # 处理工具
        tools = None
        if request.tools:
            tools = [self._adapter.to_openai_tool(tool) for tool in request.tools]
            
        # 处理结构化输出
        response_format = None
        if request.output_model is not None:
             response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.output_model.__name__,
                    "strict": True,
                    "schema": request.output_model.model_json_schema(),
                }
            }

        # 显式传递参数，避免使用 **payload 导致类型丢失
        model =request.model_name
        messages =messages
        temperature =request.generation_config.temperature if request.generation_config else None
        top_p =request.generation_config.top_p if request.generation_config else None
        max_tokens =request.generation_config.max_tokens if request.generation_config else None
        tools =tools
        response_format =response_format

        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.openai.sdk.completions.input",
            data={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
                "tools": tools,
                "response_format": response_format,
            }
        )
        response = self._client.chat.completions.create(
            model=model,
            messages=messages,  # pyright: ignore[reportArgumentType]
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            tools=tools,  # pyright: ignore[reportArgumentType]
            response_format=response_format,  # pyright: ignore[reportArgumentType]
        )
        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.openai.sdk.completions.ouput",
            data={
                "response": response,
            }
        )
        return response
