from typing import override
from dataclasses import dataclass, field

from openai import OpenAI
from pydantic import BaseModel

from src.model_provider.contracts import RawModelProviderClient
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.models import ModelErrorCode, ModelRequest, ModelResponse, ModelRepairStrategy
from src.qfaos.config.model import ModelConfig
from src.qfaos.config.model.openai_sdk import OpenaiSdkClientConfig

from src.model_provider.openai_sdk.adapter import OpenAIAdapter

@dataclass
class OpenAIModelClient(RawModelProviderClient):
    """
    OpenAI SDK 专用客户端实现。
    封装了官方 OpenAI Python SDK，并遵循 RawModelProviderClient 协议。
    """
    provider_id: str

    # 内部持有的 OpenAI 实例
    _client: OpenAI = field(init=False)
    
    # 协议要求的字段
    _observability: ObservabilityHubExports = field(init=False)
    _adapter: OpenAIAdapter | None = field(init=False, default=None)

    @override
    def set_observability(self, observability: ObservabilityHubExports) -> None:
        self._observability = observability
        if self._adapter:
            self._adapter.set_observability(observability)

    def __init__(
        self,
        *,
        provider_id: str,
        api_key: str,
        base_url: str | None = None,
        organization: str | None = None,
        project: str | None = None,
    ) -> None:
        self.provider_id = provider_id
        
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            organization=organization,
            project=project,
        )

    def __post_init__(self) -> None:
        # 由于我们手动定义了 __init__，不再需要 __post_init__ 自动调用
        pass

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
    def get_config_type(self) -> type[BaseModel]:
        return OpenaiSdkClientConfig

    @override
    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_strategy: ModelRepairStrategy | None = None,
    ) -> object:
        """
        调用 OpenAI SDK 发起请求。
        """
        if not isinstance(self._adapter, OpenAIAdapter):
            raise TypeError("OpenAIModelClient requires an OpenAIAdapter")
        assert isinstance(config, OpenaiSdkClientConfig)

        # 获取消息列表
        # DeepSeek 等 OpenAI 兼容模型会在 assistant 历史消息中要求保留
        # provider 扩展字段（如 reasoning_content），因此这里使用宽类型透传。
        messages = self._adapter.build_provider_messages(request, max_tokens=config.max_tokens)
        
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
        model = request.model_name
        temperature = config.temperature
        top_p = config.top_p
        max_tokens = config.max_tokens

        # 显式禁用 SDK 原生重试，交给 Provider 层修复机制处理
        sdk_max_retries = 0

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
                "sdk_max_retries": sdk_max_retries,
                "repair_strategy": repair_strategy,
            }
        )
        try:
            response = self._client.with_options(max_retries=sdk_max_retries).chat.completions.create(
                model=model,
                messages=messages,  # pyright: ignore[reportArgumentType]
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                tools=tools,  # pyright: ignore[reportArgumentType]
                response_format=response_format,  # pyright: ignore[reportArgumentType]
            )
        except Exception as exc:  # noqa: BLE001
            return ModelResponse(
                model_name=request.model_name,
                success=False,
                error_code=ModelErrorCode.CALL_MODEL_ERROR,
                error_message=str(exc),
            )
        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.openai.sdk.completions.ouput",
            data={
                "response": response,
            }
        )
        return response
