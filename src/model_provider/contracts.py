from collections.abc import Sequence
from typing import Protocol, TYPE_CHECKING

from src.domain.models import (
    ModelRequest,
    ModelResponse,
    ConversationMessage,
    ModelRepairStrategy,
)
from src.observability_hub.exports import ObservabilityHubExports
from src.qfaos.config.model import ModelConfig, ModelRepairConfig
from pydantic import BaseModel

if TYPE_CHECKING:
    pass

class RawModelProviderClient(Protocol):
    """
    对内模型提供商客户端协议 (Inner Interface)。
    输入为 Mapping[str, object]，输出为 LiteLLM 兼容的原始响应。
    适用于具体模型的适配器实现（如 MiniMax）。
    """
    provider_id: str
    
    # T4 扩展：支持观测与协议转换器的注入
    _observability: ObservabilityHubExports

    def set_observability(self, observability: ObservabilityHubExports) -> None:
        self._observability = observability

    def set_adapter(self, adapter: object | None) -> None:
        raise NotImplementedError

    def get_config_type(self) -> type[BaseModel]:
        """返回当前客户端接受的配置类型。"""
        raise NotImplementedError

    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_strategy: ModelRepairStrategy | None = None,
    ) -> object:
        raise NotImplementedError


class ModelProvider(Protocol):
    """
    模型提供商对外接口协议 (Outer Interface)。
    定义了模型抽象层向外暴露的核心能力。
    """
    def add_client(self, model_name: str, client: RawModelProviderClient) -> None:
        ...

    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_config: ModelRepairConfig | None = None,
    ) -> ModelResponse:
        ...

    def get_model_config_type(self, model_name: str) -> type[BaseModel] | None:
        """返回指定模型对应的配置类型。"""
        ...

    def get_default_model_configs(self) -> dict[str, ModelConfig]:
        """返回各模型的默认配置快照。"""
        ...

    def estimate_messages_token_count(
        self,
        model_name: str,
        messages: Sequence[ConversationMessage],
    ) -> int:
        ...
