from typing import override
from pydantic import BaseModel

from src.domain.models import ModelErrorCode, ModelRequest, ModelResponse, ModelRepairStrategy
from src.model_provider.openai_sdk.adapter import OpenAIAdapter
from src.model_provider.openai_sdk.client import OpenAIModelClient
from src.qfaos.config.model import ModelConfig
from src.qfaos.config.model.openai_sdk import OpenaiSdkMinimaxConfig


class OpenaiSdkMinimaxClient(OpenAIModelClient):
    """MiniMax 专用 OpenAI SDK 客户端实现。"""

    @override
    def get_config_type(self) -> type[BaseModel]:
        return OpenaiSdkMinimaxConfig

    @override
    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_strategy: ModelRepairStrategy | None = None,
    ) -> object:
        if not isinstance(self._adapter, OpenAIAdapter):
            raise TypeError("OpenaiSdkMinimaxClient requires an OpenAIAdapter")
        assert isinstance(config, OpenaiSdkMinimaxConfig)

        messages = self._adapter.build_provider_messages(request, max_tokens=config.max_tokens)

        tools = None
        if request.tools:
            tools = [self._adapter.to_openai_tool(tool) for tool in request.tools]

        response_format = None
        if request.output_model is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.output_model.__name__,
                    "strict": True,
                    "schema": request.output_model.model_json_schema(),
                },
            }

        model = request.model_name
        temperature = config.temperature
        top_p = config.top_p
        max_tokens = config.max_tokens

        # 显式禁用 SDK 原生重试，交给 Provider 层修复机制处理
        sdk_max_retries = 0

        # MiniMax 特有参数：reasoning_split
        extra_body = {
            "reasoning_split": config.reasoning_split
        }

        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.minimax.openai.sdk.completions.input",
            data={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
                "tools": tools,
                "response_format": response_format,
                "sdk_max_retries": sdk_max_retries,
                "extra_body": extra_body,
                "repair_strategy": repair_strategy,
            }
        )

        try:
            if response_format:
                response = self._client.with_options(max_retries=sdk_max_retries).chat.completions.create(
                    model=model,
                    messages=messages,  # pyright: ignore[reportArgumentType]
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    tools=tools,  # pyright: ignore[reportArgumentType]
                    response_format=response_format,  # pyright: ignore[reportArgumentType]
                    extra_body=extra_body,
                )
            else:
                response = self._client.with_options(max_retries=sdk_max_retries).chat.completions.create(
                    model=model,
                    messages=messages,  # pyright: ignore[reportArgumentType]
                    temperature=temperature,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    tools=tools,  # pyright: ignore[reportArgumentType]
                    extra_body=extra_body,
                )
        except Exception as exc:  # noqa: BLE001
            return ModelResponse(
                model_name=request.model_name,
                success=False,
                error_code=ModelErrorCode.CALL_MODEL_ERROR,
                error_message=str(exc),
            )

        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.minimax.openai.sdk.completions.output",
            data={
                "response": response,
            }
        )

        return response
