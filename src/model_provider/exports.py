from dataclasses import dataclass

from src.domain.models import ModelRequest, ModelResponse
from src.model_provider.routing.router import ModelRouter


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
    client: ModelRouter

    def invoke_sync(self, request: ModelRequest) -> ModelResponse:
        """
        通过客户端发起同步推理请求。
        
        @param request: 模型请求参数。
        @return: 模型响应结果。
        """
        return self.client.completion(request)
