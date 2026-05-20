from collections.abc import Sequence
from dataclasses import dataclass

from src.domain.models import ModelRequest, ModelResponse, ConversationMessage
from src.domain.context import ContextBudget
from src.model_provider.contracts import ModelProvider, RawModelProviderClient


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

    def get_context_budget(self, model_name: str) -> ContextBudget:
        """
        获取指定模型的上下文预算。
        
        @param model_name: 模型名称。
        @return: 上下文预算对象。
        """
        return self.client.get_context_budget(model_name)

    def invoke_sync(self, request: ModelRequest) -> ModelResponse:
        """
        通过客户端发起同步推理请求。
        
        @param request: 模型请求参数。
        @return: 模型响应结果。
        """
        return self.client.completion(request)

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
