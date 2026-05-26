from src.orchestration_engine.exports import OrchestrationEngineExports
from src.storage_memory.exports import StorageMemoryExports
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.orchestration_engine.core.hub import OrchestrationHub
from src.observability_hub.exports import ObservabilityHubExports
from src.model_provider.exports import ModelProviderExports
from src.channel_gateway.exports import ChannelGatewayExports
from src.skill_hub.exports import SkillHubExports


def initialize(
    hub: OrchestrationHub,
    execution_context: ExecutionContext,
    channel_gateway: ChannelGatewayExports,
    skill_hub: SkillHubExports,
    storage_memory: StorageMemoryExports,
    observability: ObservabilityHubExports,
    model_provider: ModelProviderExports,
) -> OrchestrationEngineExports:
    """
    编排引擎层 (Orchestration Engine) 的初始化引导函数。
    """
    return OrchestrationEngineExports(
        storage_memory=storage_memory,
        observability=observability,
        skill_hub=skill_hub,
        channel_gateway=channel_gateway,
        model_provider=model_provider,
        execution_context=execution_context,
        hub=hub,
    )
