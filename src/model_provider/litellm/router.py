from collections.abc import Sequence
from typing import Annotated, override

from src.model_provider.litellm.litellm_adapter import LiteLLMRawResponse

from pydantic import Field
from pydantic import BaseModel

from src.domain.models import (
    ModelRequest,
    ModelResponse,
    ConversationMessage,
    AssistantMessage,
)
from src.model_provider.contracts import RawModelProviderClient, ModelProvider
from src.model_provider.litellm.litellm_adapter import (
    LiteLLMAdapter,
)
from src.model_provider.core.output_parser import (
    ModelOutputParser,
)

from src.model_provider.core.input_normalizer import (
    build_user_message,
)
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.errors import format_user_facing_error
from src.domain.context import ContextBlock
from src.qfaos.config.model import ModelConfig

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
    ) -> Annotated[ModelResponse, Field(description="模型补全响应对象")]:
        """
        MP-P0-01: 显式名称匹配 (Explicit Name Matching)
        基于物理名称 (Model Name) 的直接调度匹配机制
        """
        # MP-P0-01: 路由匹配
        client = self._clients.get(request.model_name)
        if not client:
            raise ValueError(f"No suitable model provider found for '{request.model_name}'")

        trace_id = request.trace_id

        max_retries = config.max_retries
        
        current_request = request
        attempts = 0
        while True:
            try:
                self._observability.record(
                    trace_id,
                    "model.completion.started",
                    {
                        "attempts": attempts,
                        "current_request": current_request
                    },
                    "DEBUG",
                )
                # 1. 发起调用
                raw = client.completion(current_request, config)
                assert current_request.model_name is not None, "Model name is required for explicit name matching"

                # 2. 归一化响应
                assert isinstance(raw, LiteLLMRawResponse), f"Expected LiteLLMRawResponse, got {type(raw)}"
                
                response = self._adapter.build_model_response(
                    raw,
                    request=current_request,
                    output_model=current_request.output_model,
                    fallback_model_name=current_request.model_name,
                    capture_repair_error=True,
                )
                if isinstance(response, tuple):
                    response, repair_error = response
                else:
                    repair_error = None
                self._observability.record(
                    trace_id,
                    "model.completion.done",
                    {
                        "success": response.success,
                        "repair_error": repair_error,
                    },
                    "DEBUG",
                )
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    format_user_facing_error(
                        exc,
                        summary="模型调用失败",
                    )
                ) from exc

            if response.success:
                return response

            if attempts >= max_retries:
                return ModelResponse(
                    model_name=response.model_name,
                    success=False,
                    content=response.content,
                    tool_calls=response.tool_calls,
                    reasoning_content=response.reasoning_content,
                    usage=response.usage,
                    parsed_output=response.parsed_output,
                    error_code=response.error_code,
                    error_message=response.error_message,
                )

            attempts += 1
            if repair_error is None:
                raise RuntimeError(
                    format_user_facing_error(
                        RuntimeError("模型响应解析失败但是没有repair_error"),
                        summary="模型响应解析失败但是没有repair_error",
                    )
                ) from repair_error
            repair_prompt = repair_error.to_repair_prompt()
            repair_message = build_user_message(
                current_request.model_name, 
                repair_prompt,
                token_estimator=self._adapter.estimate_messages_token_count,
            )
            repair_block = ContextBlock.message_block(
                block_id=f"repair_{trace_id}_{attempts}",
                message=repair_message,
            )
            new_blocks: list[ContextBlock] = []
            
            # 由于 ModelResponse 不再包含 assistant_message，我们需要从 content/tool_calls 重建它用于重试上下文
            if response.content or response.tool_calls:
                assistant_message = AssistantMessage(
                    content=response.content,
                    tool_calls=response.tool_calls,
                    reasoning_content=response.reasoning_content,
                    token_count=0, # 重试时暂时不计入 token 统计，或者由 adapter 重新估算
                )
                new_blocks.append(
                    ContextBlock.message_block(
                        block_id=f"failed_assistant_{trace_id}_{attempts}",
                        message=assistant_message,
                    )
                )
            new_blocks.append(repair_block)
            current_request = ModelRequest(
                trace_id=trace_id,
                model_name=current_request.model_name,
                system_parts=current_request.system_parts,
                context_blocks=current_request.context_blocks + tuple(new_blocks),
                tools=current_request.tools,
                output_model=current_request.output_model,
            )
