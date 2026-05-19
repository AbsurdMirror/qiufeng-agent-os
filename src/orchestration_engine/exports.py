from dataclasses import dataclass

from src.storage_memory.exports import StorageMemoryExports
from src.observability_hub.exports import ObservabilityHubExports
from src.skill_hub.exports import SkillHubExports
from src.channel_gateway.exports import ChannelGatewayExports
from src.model_provider.exports import ModelProviderExports
from .contracts import CustomExecutionHandler
from .context.execution_context import ExecutionContext
from .runtime.base_orchestrator import BaseOrchestrator


@dataclass(frozen=True)
class OrchestrationEngineExports:
    """
    编排引擎层的强类型模块导出容器。
    
    设计意图：
    将编排层的核心功能（处理器注册、引擎运行）以强类型方法的形式暴露给其他层。
    使用方法而非变量，以支持 IDE 的“跳转到定义”功能，提升开发体验。
    """
    storage_memory: StorageMemoryExports
    observability: ObservabilityHubExports
    skill_hub: SkillHubExports
    channel_gateway: ChannelGatewayExports
    model_provider: ModelProviderExports
    execution_context: ExecutionContext
    orchestrator: BaseOrchestrator

    def register_handler(self, handler: CustomExecutionHandler) -> None:
        """
        注册自定义执行处理器。
        
        @param handler: 实现了 CustomExecutionHandler 接口的处理器实例。
        """
        self.orchestrator.register_handler(handler)

    def run(self) -> None:
        """
        启动编排引擎，开始监听并处理事件。
        """
        self.orchestrator.run()
