from typing import override
from dataclasses import dataclass, field
from src.model_provider.litellm.litellm_lib import litellm, register_model_cost

from src.domain.models import ModelResponse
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
        model_name: str | None = None,
        base_url: str | None = None,
        max_tokens: int = 204800,
        input_cost: float = 0.0,
        output_cost: float = 0.0,
        adapter: LiteLLMAdapter | None = None,
    ) -> None:
        self.provider_id: str = "custom"
        self._api_key: str | None = api_key
        self._model_name: str | None = model_name
        self._base_url: str | None = base_url
        self.max_tokens: int = max_tokens
        self._input_cost: float = input_cost
        self._output_cost: float = output_cost
        self._observability: ObservabilityHubExports = observability
        self._adapter = adapter

        # 动态注册模型到 litellm
        if self._model_name:
            reg_model_name = self._model_name
            if "/" not in reg_model_name:
                reg_model_name = f"openai/{reg_model_name}"
            
            register_model_cost(
                model_name=reg_model_name,
                max_tokens=self.max_tokens,
                input_cost_per_token=self._input_cost,
                output_cost_per_token=self._output_cost,
            )

    @override
    def set_adapter(self, adapter: object | None) -> None:
        if adapter is None:
            self._adapter = None
            return
            
        if not isinstance(adapter, LiteLLMAdapter):
            raise TypeError(f"CustomModelProviderClient requires LiteLLMAdapter, got {type(adapter)}")
        self._adapter = adapter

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
            configured_model=self._model_name,
            base_url=self._base_url,
            metadata={"provider": "custom"},
        )
        if not litellm_state.available:
            state.reason = litellm_state.reason
            return state
        if not self._api_key:
            state.reason = "custom_api_key_missing"
            return state
        if not self._model_name:
            state.reason = "custom_model_missing"
            return state
        
        state.available = True
        state.status = "ready"
        return state

    @override
    def completion(self, request: ModelRequest) -> LiteLLMRawResponse:
        """
        Custom 模型的唯一模型调用入口。
        """
        runtime_state = self._probe_runtime()
        if not runtime_state.available:
            return _build_degraded_response(
                runtime_state=runtime_state,
            )

        assert self._adapter is not None

        try:
            # 由模型层内部基于 block 结构做最终裁剪，然后展开为 provider 消息。
            messages = self._adapter.build_provider_messages(request)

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
                temperature = request.temperature,
                top_p = request.top_p,
                max_tokens = request.max_tokens,
                tools = tools,
                response_format = response_format,
                api_key = self._api_key,
                base_url = self._base_url
            )
        except Exception as exc:
            from src.domain.errors import format_user_facing_error

            raise RuntimeError(
                format_user_facing_error(
                    exc,
                    summary="Custom 模型请求失败",
                )
            ) from exc
        return response


def _build_degraded_response(
    runtime_state: CustomRuntimeState,
) -> ModelResponse:
    """构造 LiteLLM 兼容的降级 raw 响应。"""
    return ModelResponse(
        model_name="custom-model",
        success=False,
        finish_reason="error",
        provider_id="custom",
        error_code=runtime_state.reason or "custom_runtime_unavailable",
        error_message=runtime_state.reason or "custom_runtime_unavailable",
        raw_response={
            "status": runtime_state.status,
            "reason": runtime_state.reason or "custom_runtime_unavailable",
            "runtime": runtime_state.to_dict(),
        },
    )
