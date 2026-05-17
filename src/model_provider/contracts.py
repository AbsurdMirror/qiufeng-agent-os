from typing import Protocol

from src.domain.models import (
    ModelRequest,
)
from src.observability_hub.exports import ObservabilityHubExports
from src.model_provider.providers.litellm_adapter import LiteLLMAdapter, LiteLLMRawResponse

class RawModelProviderClient(Protocol):
    """
    对内模型提供商客户端协议 (Inner Interface)。
    输入为 Mapping[str, object]，输出为 LiteLLM 兼容的原始响应。
    适用于具体模型的适配器实现（如 MiniMax）。
    """
    provider_id: str
    
    # T4 扩展：支持观测与协议转换器的注入
    _observability: ObservabilityHubExports
    _adapter: LiteLLMAdapter | None = None

    def set_observability(self, observability: ObservabilityHubExports) -> None:
        self._observability = observability

    def set_adapter(self, adapter: LiteLLMAdapter | None) -> None:
        self._adapter = adapter

    def completion(self, request: ModelRequest) -> LiteLLMRawResponse:
        raise NotImplementedError
