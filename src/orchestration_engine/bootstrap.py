from src.orchestration_engine.exports import OrchestrationEngineExports
from src.storage_memory.exports import StorageMemoryExports
from src.orchestration_engine.context.state_context_manager import StateContextManager
from src.orchestration_engine.context.execution_context import ExecutionContext
from src.observability_hub.exports import ObservabilityHubExports
from src.model_provider.routing.router import ModelRouter
from src.channel_gateway.exports import ChannelGatewayExports
from src.skill_hub.exports import SkillHubExports
from src.orchestration_engine.runtime.base_orchestrator import BaseOrchestrator


def initialize(
    orchestrator: BaseOrchestrator,
    channel_gateway: ChannelGatewayExports,
    skill_hub: SkillHubExports,
    storage_memory: StorageMemoryExports,
    observability: ObservabilityHubExports,
    model_provider: ModelRouter,
) -> OrchestrationEngineExports:
    """
    编排引擎层 (Orchestration Engine) 的初始化引导函数。
    """
    state_manager = StateContextManager(storage_memory, model_provider)
    
    execution_ctx = ExecutionContext(
        state_manager=state_manager,
        skill_hub=skill_hub,
        storage_memory=storage_memory,
        model_router=model_provider,
        channel_gateway=channel_gateway,
        observability=observability,
    )

    return OrchestrationEngineExports(
        storage_memory=storage_memory,
        observability=observability,
        skill_hub=skill_hub,
        channel_gateway=channel_gateway,
        model_provider=model_provider,
        execution_context=execution_ctx,
        register_handler=orchestrator.register_handler,
        run=orchestrator.run,
    )
