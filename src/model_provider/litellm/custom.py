from typing import override
from dataclasses import dataclass, field

from src.model_provider.litellm.litellm_lib import litellm

from pydantic import BaseModel

from src.domain.models import ModelErrorCode, ModelResponse, ModelRepairStrategy
from src.domain.types import Serializable
from src.model_provider.contracts import RawModelProviderClient
from src.model_provider.litellm.litellm_adapter import (
    probe_litellm_runtime, 
    LiteLLMAdapter,
    LiteLLMRawResponse,
)
from src.domain.translators.schema_translator import SchemaTranslator
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.models import ModelRequest
from src.qfaos.config.model import ModelConfig
from src.qfaos.config.model.litellm import LitellmCustomConfig


@dataclass
class CustomRuntimeState:
    litellm_installed: bool
    api_key_configured: bool
    available: bool
    status: str
    reason: str | None = None
    litellm_version: str | None = None
    configured_model: str | None = None
    base_url: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Serializable]:
        return {
            "litellm_installed": self.litellm_installed,
            "api_key_configured": self.api_key_configured,
            "available": self.available,
            "status": self.status,
            "reason": self.reason,
            "litellm_version": self.litellm_version,
            "configured_model": self.configured_model,
            "base_url": self.base_url,
            "metadata": dict(self.metadata),
        }


class CustomModelProviderClient(RawModelProviderClient):
    """
    自定义模型供应商的具体客户端实现。
    """
    _adapter: LiteLLMAdapter | None

    def __init__(
        self,
        *,
        observability: ObservabilityHubExports,
        api_key: str | None = None,
        base_url: str | None = None,
        adapter: LiteLLMAdapter | None = None,
    ) -> None:
        self.provider_id: str = "custom"
        self._api_key: str | None = api_key
        self._base_url: str | None = base_url
        self._observability: ObservabilityHubExports = observability
        self._adapter = adapter

    @override
    def set_adapter(self, adapter: object | None) -> None:
        if adapter is None:
            self._adapter = None
            return
            
        if not isinstance(adapter, LiteLLMAdapter):
            raise TypeError(f"CustomModelProviderClient requires LiteLLMAdapter, got {type(adapter)}")
        self._adapter = adapter

    @override
    def get_config_type(self) -> type[BaseModel]:
        return LitellmCustomConfig

    def _record(self, trace_id: str, event: str, payload: Serializable, level: str = "DEBUG") -> None:
        self._observability.record(trace_id, event, payload, level)

    def _probe_runtime(self) -> CustomRuntimeState:
        """探测当前运行环境是否满足调用 Custom 模型的条件"""
        litellm_state = probe_litellm_runtime()
        state = CustomRuntimeState(
            litellm_installed=litellm_state.litellm_installed,
            api_key_configured=bool(self._api_key),
            available=False,
            status="degraded",
            reason=None,
            litellm_version=litellm_state.litellm_version,
            configured_model=None,
            base_url=self._base_url,
            metadata={"provider": "custom"},
        )
        if not litellm_state.available:
            state.reason = litellm_state.reason
            return state
        if not self._api_key:
            state.reason = "custom_api_key_missing"
            return state
        
        state.available = True
        state.status = "ready"
        return state

    @override
    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_strategy: ModelRepairStrategy | None = None,
    ) -> LiteLLMRawResponse:
        """
        Custom 模型的唯一模型调用入口。
        """
        runtime_state = self._probe_runtime()
        if not runtime_state.available:
            return _build_degraded_response(
                runtime_state=runtime_state,
            )

        assert self._adapter is not None
        assert isinstance(config, LitellmCustomConfig)

        try:
            # 由模型层内部基于 block 结构做最终裁剪，然后展开为 provider 消息。
            messages = self._adapter.build_provider_messages(request, max_tokens=config.max_tokens)

            tools = None
            response_format = None
            if request.tools:
                tools = [self._adapter.to_litellm_tool(tool) for tool in request.tools]
            
            if request.output_model is not None:
                # 使用 SchemaTranslator 转换为 LLM 友好的 JSON Schema
                response_format = SchemaTranslator.model_to_schema(request.output_model, is_input=False)
            
            # 调用 litellm.completion，透传 api_key 和 base_url
            # 如果没有指定 provider 前缀，默认为 openai/
            full_model_name = request.model_name
            if "/" not in full_model_name:
                full_model_name = f"openai/{full_model_name}"

            response = litellm.completion( # pyright: ignore[reportUnknownMemberType]
                model = full_model_name,
                messages = messages,
                temperature = config.temperature,
                top_p = config.top_p,
                max_tokens = config.max_tokens,
                tools = tools,
                response_format = response_format,
                api_key = self._api_key,
                base_url = self._base_url,
                max_retries = 0  # 显式禁用 SDK 原生重试
            )
        except Exception as exc:  # noqa: BLE001
            return ModelResponse(
                model_name=request.model_name,
                success=False,
                error_code=ModelErrorCode.CALL_MODEL_ERROR,
                error_message=str(exc),
            )
        return response


def _build_degraded_response(
    runtime_state: CustomRuntimeState,
) -> ModelResponse:
    """构造 LiteLLM 兼容的降级 raw 响应。"""
    return ModelResponse(
        model_name="custom-model",
        success=False,
        error_code=runtime_state.reason or "custom_runtime_unavailable",
        error_message=runtime_state.reason or f"custom_runtime_unavailable: {runtime_state.status}",
    )
