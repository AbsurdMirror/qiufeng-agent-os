from collections.abc import Callable
from dataclasses import dataclass

from src.storage_memory.exports import StorageMemoryExports
from src.observability_hub.exports import ObservabilityHubExports
from src.skill_hub.exports import SkillHubExports
from src.channel_gateway.exports import ChannelGatewayExports
from src.model_provider.routing.router import ModelRouter
from .contracts import CustomExecutionHandler
from .context.execution_context import ExecutionContext


@dataclass(frozen=True)
class OrchestrationEngineExports:
    storage_memory: StorageMemoryExports
    observability: ObservabilityHubExports
    skill_hub: SkillHubExports
    channel_gateway: ChannelGatewayExports
    model_provider: ModelRouter
    execution_context: ExecutionContext

    register_handler: Callable[[CustomExecutionHandler], None]
    run: Callable[[], None]
