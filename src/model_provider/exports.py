from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from src.domain.models import ModelRequest, ModelResponse, ConversationMessage
from src.model_provider.contracts import ModelProvider, RawModelProviderClient
from src.qfaos.config.model import ModelConfig, ModelRepairConfig


@dataclass(frozen=True)
class ModelProviderExports:
    """
    模型抽象层的强类型模块导出容器。
    
    设计意图：
    将模型层的核心功能（同步推理调用）以强类型方法的形式暴露给其他层。
    使用方法而非变量，以支持 IDE 的“跳转到定义”功能，提升开发体验。
    """
    layer: str
    status: str
    client: ModelProvider

    def add_client(self, model_name: str, client: RawModelProviderClient) -> None:
        """
        动态添加一个新的模型客户端。
        
        @param model_name: 模型名称。
        @param client: 具体的模型提供商客户端。
        """
        return self.client.add_client(model_name, client)

    def invoke_sync(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_config: ModelRepairConfig | None = None,
    ) -> ModelResponse:
        """
        通过客户端发起同步推理请求。
        
        @param request: 模型请求参数。
        @return: 模型响应结果。
        """
        return self.client.completion(request, config, repair_config=repair_config)

    def estimate_messages_token_count(
        self,
        model_name: str,
        messages: Sequence[ConversationMessage],
    ) -> int:
        """
        估算消息 Token 数。
        
        @param model_name: 模型名称。
        @param messages: 消息列表。
        @return: Token 数。
        """
        return self.client.estimate_messages_token_count(model_name, messages)

    def get_model_config_type(self, model_name: str) -> type[BaseModel] | None:
        """
        获取指定模型对应的配置类型。
        
        @param model_name: 模型名称。
        @return: 配置类型；找不到则返回 None。
        """
        return self.client.get_model_config_type(model_name)

    def get_default_model_configs(self) -> dict[str, ModelConfig]:
        """
        获取所有模型的默认配置快照。
        
        @return: 以 model_name 为键的默认配置映射。
        """
        return self.client.get_default_model_configs()
