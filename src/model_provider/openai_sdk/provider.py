from collections.abc import Sequence
from typing import Annotated, override

from pydantic import Field
from pydantic import BaseModel
from openai.types.chat import ChatCompletion

from src.domain.context import ContextBlock
from src.domain.models import (
    ModelRequest,
    ModelResponse,
    ConversationMessage,
    AssistantMessage,
)
from src.model_provider.contracts import ModelProvider, RawModelProviderClient
from src.model_provider.openai_sdk.client import OpenAIModelClient
from src.model_provider.openai_sdk.adapter import OpenAIAdapter
from src.model_provider.core.output_parser import ModelOutputParser
from src.model_provider.core.input_normalizer import (
    build_user_message,
)
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.errors import format_user_facing_error
from src.qfaos.config.model import ModelConfig

class OpenaiSDKModelProvider(ModelProvider):
    """
    基于 OpenAI 官方 SDK 的模型提供商实现。
    与 LiteLLMModelProvider 并列，直接与 OpenAI 接口交互。
    """
    def __init__(
        self,
        clients: dict[str, OpenAIModelClient],
        client_configs: dict[str, ModelConfig],
        observability: ObservabilityHubExports,
    ):
        self._clients: dict[str, OpenAIModelClient] = clients
        self._client_configs: dict[str, ModelConfig] = client_configs
        self._observability: ObservabilityHubExports = observability
        self._parser: ModelOutputParser = ModelOutputParser(observability=observability)
        self._adapter: OpenAIAdapter = OpenAIAdapter(observability=observability, parser=self._parser)
        
        # 为初始客户端注入依赖
        for client in self._clients.values():
            self._inject_dependencies(client)

    def _inject_dependencies(self, client: OpenAIModelClient) -> None:
        """为客户端注入 observability 和 adapter。"""
        client.set_observability(self._observability)
        client.set_adapter(self._adapter)

    @override
    def add_client(self, model_name: str, client: RawModelProviderClient) -> None:
        if not isinstance(client, OpenAIModelClient):
            raise TypeError("OpenaiSDKModelProvider requires OpenAIModelClient")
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
        核心补全逻辑，包含重试与修复机制。
        """
        client = self._clients.get(request.model_name)
        if not client:
            raise ValueError(f"No OpenAI SDK client found for '{request.model_name}'")

        trace_id = request.trace_id
        
        max_retries = config.max_retries
        
        current_request = request
        attempts = 0
        while True:
            try:
                self._observability.record(
                    trace_id,
                    "model.openai_sdk.completion.started",
                    {
                        "attempts": attempts,
                        "current_request": current_request
                    },
                    "DEBUG",
                )
                
                # 1. 发起请求
                raw = client.completion(current_request, config)
                
                # 2. 归一化响应
                # 注意：raw 在这里是 ChatCompletion 对象
                assert isinstance(raw, ChatCompletion), f"Expected ChatCompletion, got {type(raw)}"
                
                response_data = self._adapter.build_model_response(
                    raw,
                    request=current_request,
                    output_model=current_request.output_model,
                    fallback_model_name=current_request.model_name,
                    capture_repair_error=True,
                )
                
                if isinstance(response_data, tuple):
                    response, repair_error = response_data
                else:
                    response, repair_error = response_data, None

                self._observability.record(
                    trace_id,
                    "model.openai_sdk.completion.done",
                    {
                        "success": response.success,
                        "repair_error": repair_error,
                    },
                    "DEBUG",
                )
            except Exception as exc:
                raise RuntimeError(
                    format_user_facing_error(
                        exc,
                        summary="OpenAI SDK 调用失败",
                    )
                ) from exc

            # 3. 检查结果
            if response.success:
                return response

            # 4. 达到最大重试次数
            if attempts >= max_retries:
                return response

            # 5. 准备修复并重试
            attempts += 1
            if repair_error is None:
                # 理论上不应该发生，除非 build_model_response 逻辑有误
                return response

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
            # 重建 AssistantMessage 用于重试上下文
            if response.content or response.tool_calls:
                assistant_message = AssistantMessage(
                    content=response.content,
                    tool_calls=response.tool_calls,
                    reasoning_content=response.reasoning_content,
                    token_count=0,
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
