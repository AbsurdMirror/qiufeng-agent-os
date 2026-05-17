from typing import override
from dataclasses import dataclass, field
from src.model_provider.litellm_lib import litellm

from src.domain.models import ModelResponse
from src.domain.errors import ModelTokenOverflowError
from src.domain.types import Serializable
from src.model_provider.contracts import RawModelProviderClient
from src.model_provider.providers.litellm_adapter import (
    probe_litellm_runtime, 
    LiteLLMAdapter,
    LiteLLMRawResponse,
)
from src.domain.translators.schema_translator import SchemaTranslator
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.models import ModelRequest


@dataclass
class MiniMaxRuntimeState:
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


class MiniMaxModelProviderClient(RawModelProviderClient):
    """
    MiniMax 模型供应商的具体客户端实现。
    """
    def __init__(
        self,
        *,
        observability: ObservabilityHubExports,
        api_key: str | None = None,
        model_name: str | None = None,
        base_url: str | None = None,
        adapter: LiteLLMAdapter | None = None,
    ) -> None:
        self.provider_id: str = "minimax"
        self._api_key: str | None = api_key
        self._model_name: str | None = model_name
        self._base_url: str | None = base_url
        self._observability: ObservabilityHubExports = observability
        self._adapter: LiteLLMAdapter | None = adapter

    def _record(self, trace_id: str, event: str, payload: Serializable, level: str = "DEBUG") -> None:
        self._observability.record(trace_id, {"event": event, "payload": payload}, level)

    def _probe_runtime(self) -> MiniMaxRuntimeState:
        """探测当前运行环境是否满足调用 MiniMax 的条件"""
        litellm_state = probe_litellm_runtime()
        state = MiniMaxRuntimeState(
            litellm_installed=litellm_state.litellm_installed,
            api_key_configured=bool(self._api_key),
            available=False,
            status="degraded",
            reason=None,
            litellm_version=litellm_state.litellm_version,
            configured_model=self._model_name,
            base_url=self._base_url,
            metadata={"provider": "minimax"},
        )
        if not litellm_state.available:
            state.reason = litellm_state.reason
            return state
        if not self._api_key:
            state.reason = "minimax_api_key_missing"
            return state
        if not self._model_name:
            state.reason = "minimax_model_missing"
            return state
        
        state.available = True
        state.status = "ready"
        return state

    @override
    def completion(self, request: ModelRequest) -> LiteLLMRawResponse:
        """
        MiniMax 的唯一模型调用入口。

        该函数只做两件事：
        1. 运行时条件检查（依赖/API Key/模型配置）；
        2. 调用 LiteLLM completion 并返回 LiteLLM 标准 raw 响应。
        """
        runtime_state = self._probe_runtime()
        if not runtime_state.available:
            return _build_degraded_response(
                runtime_state=runtime_state,
            )

        assert request.model_name is not None
        assert request.messages is not None
        assert self._adapter is not None

        try:
            # 计算需要预留给模型输出的 Token 数
            reserved_output_tokens = request.max_tokens
            assert reserved_output_tokens > 0

            # 调用适配器进行裁剪与归一化 (包含 System Merging，返回 LiteLLM 格式)
            messages = self._adapter.trim_messages(
                request.messages,
                model=self._model_name or "gpt-3.5-turbo",
                trim_ratio=0.75,
                reserved_output_tokens=reserved_output_tokens,
                trace_id=request.trace_id,
            )

            tools = None
            response_format = None
            if request.tools:
                tools = [self._adapter.to_litellm_tool(tool) for tool in request.tools]
            if request.output_model is not None:
                # 使用 SchemaTranslator 转换为 LLM 友好的 JSON Schema
                response_format = SchemaTranslator.model_to_schema(request.output_model, is_input=False)
            
            # litellm._turn_on_debug()
            print("litellm.completion messages is: ", messages)
            response = litellm.completion( # pyright: ignore[reportUnknownMemberType]
                model = request.model_name,
                messages = messages,
                temperature = request.temperature,
                top_p = request.top_p,
                max_tokens = request.max_tokens,
                tools = tools,
                response_format = response_format,
                api_key = self._api_key,
                base_url = self._base_url
            )
        except ModelTokenOverflowError as exc:
            from src.domain.errors import format_user_facing_error

            message = format_user_facing_error(
                exc,
                summary="MiniMax 请求 Token 超限",
            )
            print(message)

            return ModelResponse(
                success=False,
                model_name=self._model_name or "minimax-model",
                content="",
                finish_reason="error",
                provider_id=self.provider_id,
                repair_reason="token_limit_exceeded",
                raw={
                    "reason": "token_limit_exceeded",
                    "message": message,
                    "budget": exc.budget,
                    "actual": exc.actual,
                    "runtime": runtime_state.to_dict(),
                },
            )
        except Exception as exc:
            from src.domain.errors import format_user_facing_error

            raise RuntimeError(
                format_user_facing_error(
                    exc,
                    summary="MiniMax 请求失败",
                )
            ) from exc
        return response


def _build_degraded_response(
    runtime_state: MiniMaxRuntimeState,
) -> ModelResponse:
    """构造 LiteLLM 兼容的降级 raw 响应。"""
    return ModelResponse(
        success=False,
        model_name="minimax-model",
        content="",
        finish_reason="error",
        provider_id="minimax",
        repair_reason=runtime_state.reason or "minimax_runtime_unavailable",
        raw={
            "status": runtime_state.status,
            "reason": runtime_state.reason or "minimax_runtime_unavailable",
            "runtime": runtime_state.to_dict(),
        },
    )
