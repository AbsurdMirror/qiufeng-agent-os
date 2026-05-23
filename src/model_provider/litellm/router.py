from collections.abc import Sequence
from typing import Annotated, override

from src.model_provider.litellm.litellm_adapter import LiteLLMRawResponse

from pydantic import Field
from pydantic import BaseModel

from src.model_provider.core.repairer import (
    BaseModelRepairer,
    ModelRepairBlock,
)
from src.domain.models import (
    ModelRequest,
    ModelResponse,
    ConversationMessage,
    ModelErrorCode,
    ModelRepairStrategy,
)
from src.model_provider.contracts import RawModelProviderClient, ModelProvider
from src.model_provider.litellm.litellm_adapter import (
    LiteLLMAdapter,
)
from src.model_provider.core.output_parser import (
    ModelOutputParser,
)

from src.observability_hub.exports import ObservabilityHubExports
from src.qfaos.config.model import ModelConfig, ModelRepairConfig


class LiteLLMModelProvider(ModelProvider):
    """
    基于 LiteLLM 的模型提供商实现。
    实现 T4 阶段的 MP-P0-01 (名称匹配)
    它就像个智能电话分机：接到请求后，根据名字呼叫确切的大模型实例。
    """
    def __init__(
        self,
        clients: dict[str, RawModelProviderClient],
        client_configs: dict[str, ModelConfig],
        observability: ObservabilityHubExports,
    ):
        """
        :param clients: A dictionary mapping model names or logical tags to specific client implementations.
        :param observability: 可选的监控模块导出对象。
        """
        self._clients: dict[str, RawModelProviderClient] = clients
        self._client_configs: dict[str, ModelConfig] = client_configs
        self._observability: ObservabilityHubExports = observability
        self._parser: ModelOutputParser = ModelOutputParser(observability=observability)
        self._adapter: LiteLLMAdapter = LiteLLMAdapter(observability=observability, parser=self._parser)
        self._repairer: BaseModelRepairer = BaseModelRepairer()
        
        # 自动为初始客户端注入依赖
        for client in self._clients.values():
            self._inject_dependencies(client)

    def _inject_dependencies(self, client: RawModelProviderClient) -> None:
        """为客户端注入 observability 和 adapter (如果支持)"""
        client.set_observability(self._observability)
        client.set_adapter(self._adapter)

    @override
    def add_client(self, model_name: str, client: RawModelProviderClient) -> None:
        self._inject_dependencies(client)
        self._clients[model_name] = client

    @override
    def estimate_messages_token_count(
        self,
        model_name: str,
        messages: Sequence[ConversationMessage],
    ) -> int:
        """估算消息 Token 数"""
        return self._adapter.estimate_messages_token_count(model_name, messages)

    @override
    def get_model_config_type(self, model_name: str) -> type[BaseModel] | None:
        """返回指定模型对应的配置类型。"""
        client = self._clients.get(model_name)
        if not client:
            return None
        return client.get_config_type()

    @override
    def get_default_model_configs(self) -> dict[str, ModelConfig]:
        """返回各模型的默认配置快照。"""
        return {model_name: config.model_copy(deep=True) for model_name, config in self._client_configs.items()}

    @override
    def completion(
        self,
        request: Annotated[ModelRequest, Field(description="模型补全请求对象")],
        config: Annotated[ModelConfig, Field(description="模型配置对象")],
        repair_config: ModelRepairConfig | None = None,
    ) -> Annotated[ModelResponse, Field(description="模型补全响应对象")]:
        """
        核心补全逻辑，包含根据 repair_config 驱动的嵌套自动修复逻辑。
        """
        client = self._clients.get(request.model_name)
        if not client:
            raise ValueError(f"No suitable model provider found for '{request.model_name}'")

        trace_id = request.trace_id
        current_request = request
        
        # 根修复容器
        root_repair_block = ModelRepairBlock(
            error_code="root",
            strategies=[],
        )
        # 活跃修复块栈
        repair_stack: list[ModelRepairBlock] = [root_repair_block]
        
        # 修复历史记录
        repair_history: list[tuple[ModelErrorCode | str, ModelRepairStrategy]] = []
        
        # 全局计数与保护
        total_attempts = 0
        max_total_attempts = 10

        # 获取修复策略序列
        actual_repair_config = repair_config or ModelRepairConfig()
        
        response: ModelResponse | None = None
        current_strategy: ModelRepairStrategy | None = None
        
        while total_attempts < max_total_attempts:
            self._observability.record(
                trace_id,
                "model.completion.attempt",
                {"request": current_request, "total_attempts": total_attempts, "repair_strategy": current_strategy},
                "DEBUG",
            )
            
            # 1. 发起调用
            raw = client.completion(current_request, config, repair_strategy=current_strategy)
            
            # 2. 归一化响应
            if isinstance(raw, ModelResponse):
                response = raw
            else:
                assert isinstance(raw, LiteLLMRawResponse), f"Expected LiteLLMRawResponse, got {type(raw)}"
                response_data = self._adapter.build_model_response(
                    raw,
                    request=current_request,
                    output_model=current_request.output_model,
                    fallback_model_name=current_request.model_name,
                    capture_repair_error=True,
                )
                if isinstance(response_data, tuple):
                    response, _ = response_data
                else:
                    response = response_data

            # 3. 检查是否成功
            if response.success:
                return ModelResponse(
                    model_name=response.model_name,
                    success=True,
                    content=response.content,
                    tool_calls=response.tool_calls,
                    reasoning_content=response.reasoning_content,
                    usage=response.usage,
                    parsed_output=response.parsed_output,
                    repaired_context_blocks=tuple(root_repair_block.flatten()),
                )

            # 4. 尝试修复
            total_attempts += 1
            error_code = response.error_code or ModelErrorCode.UNKNOWN_ERROR
            if not isinstance(error_code, ModelErrorCode):
                try:
                    error_code = ModelErrorCode(str(error_code))
                except ValueError:
                    error_code = ModelErrorCode.UNKNOWN_ERROR

            strategies = actual_repair_config.repair_strategies.get(error_code, [])
            if not strategies:
                break
            
            # 创建修复块并解析策略
            current_repair_block = ModelRepairBlock(
                error_code=error_code,
                strategies=strategies
            )
            
            strategy = current_repair_block.resolve_strategy(total_attempts)
            if not strategy:
                break
            
            current_strategy = strategy
                
            # 记录修复过程
            repair_stack[-1].steps.append(current_repair_block)
            repair_stack.append(current_repair_block)
            
            new_blocks = self._repairer.repair(
                strategy, 
                current_request, 
                response,
                history=repair_history
            )
            
            if new_blocks:
                current_repair_block.steps.extend(new_blocks)
                
                current_request = ModelRequest(
                    trace_id=request.trace_id,
                    model_name=request.model_name,
                    system_parts=request.system_parts,
                    context_blocks=current_request.context_blocks + tuple(new_blocks),
                    tools=request.tools,
                    output_model=request.output_model,
                )
                repair_history.append((error_code, strategy))
            else:
                repair_history.append((error_code, strategy))
                pass
            
        if response is None:
            raise RuntimeError("模型调用循环未产生任何响应")

        return ModelResponse(
            model_name=response.model_name,
            success=response.success,
            content=response.content,
            tool_calls=response.tool_calls,
            reasoning_content=response.reasoning_content,
            usage=response.usage,
            parsed_output=response.parsed_output,
            repaired_context_blocks=tuple(root_repair_block.flatten()),
            error_code=response.error_code,
            error_message=response.error_message,
        )
