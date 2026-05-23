from typing import Literal, override

from pydantic import BaseModel

from src.domain.models import ModelErrorCode, ModelRequest, ModelResponse, ModelRepairStrategy
from src.model_provider.openai_sdk.adapter import OpenAIAdapter
from src.model_provider.openai_sdk.client import OpenAIModelClient
from src.qfaos.config.model import ModelConfig
from src.qfaos.config.model.openai_sdk import (
    OpenaiSdkDeepseekConfig,
    OpenaiSdkDeepseekNamedToolChoiceConfig,
)


class DeepSeekModelClient(OpenAIModelClient):
    """DeepSeek 专用 OpenAI SDK 客户端实现。"""

    @override
    def get_config_type(self) -> type[BaseModel]:
        return OpenaiSdkDeepseekConfig

    @override
    def completion(
        self, 
        request: ModelRequest, 
        config: ModelConfig,
        repair_strategy: ModelRepairStrategy | None = None,
    ) -> object:
        if not isinstance(self._adapter, OpenAIAdapter):
            raise TypeError("DeepSeekModelClient requires an OpenAIAdapter")
        assert isinstance(config, OpenaiSdkDeepseekConfig)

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
        elif config.response_format_type is not None:
            response_format = {"type": config.response_format_type}

        thinking = self._build_thinking(config)
        tool_choice = self._build_tool_choice(config)
        stop = config.stop
        logprobs = config.logprobs
        top_logprobs = config.top_logprobs
        frequency_penalty = config.frequency_penalty
        presence_penalty = config.presence_penalty

        model = request.model_name
        temperature = config.temperature
        top_p = config.top_p
        max_tokens = config.max_tokens

        # 显式禁用 SDK 原生重试
        sdk_max_retries = 0

        self._observability.record(
            trace_id=request.trace_id,
            event_name="model.openai.sdk.deepseek.completions.input",
            data={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
                "tools": tools,
                "response_format": response_format,
                "thinking": thinking,
                "tool_choice": tool_choice,
                "stop": stop,
                "logprobs": logprobs,
                "top_logprobs": top_logprobs,
                "frequency_penalty": frequency_penalty,
                "presence_penalty": presence_penalty,
                "sdk_max_retries": sdk_max_retries,
                "repair_strategy": repair_strategy,
            },
        )
        try:
            response = self._client.with_options(max_retries=sdk_max_retries).chat.completions.create(
                model=model,
                messages=messages,  # pyright: ignore[reportArgumentType]
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                tools=tools,  # pyright: ignore[reportArgumentType]
                tool_choice=tool_choice,  # pyright: ignore[reportArgumentType]
                response_format=response_format,  # pyright: ignore[reportArgumentType]
                stop=stop,
                logprobs=logprobs,
                top_logprobs=top_logprobs,
                frequency_penalty=frequency_penalty,
                presence_penalty=presence_penalty,
                extra_body={"thinking": thinking} if thinking is not None else None,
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
            event_name="model.openai.sdk.deepseek.completions.output",
            data={"response": response},
        )
        return response

    def _build_thinking(self, config: OpenaiSdkDeepseekConfig) -> dict[str, str] | None:
        if config.thinking is None:
            return None

        payload: dict[str, str] = {"type": config.thinking.type}
        normalized_reasoning_effort = self._normalize_reasoning_effort(config.thinking.reasoning_effort)
        if normalized_reasoning_effort is not None:
            payload["reasoning_effort"] = normalized_reasoning_effort
        return payload

    def _normalize_reasoning_effort(
        self,
        reasoning_effort: Literal["low", "medium", "high", "max", "xhigh"] | None,
    ) -> Literal["high", "max"] | None:
        if reasoning_effort is None:
            return None
        if reasoning_effort in ("low", "medium", "high"):
            return "high"
        return "max"

    def _build_tool_choice(
        self,
        config: OpenaiSdkDeepseekConfig,
    ) -> str | dict[str, object] | None:
        tool_choice = config.tool_choice
        if tool_choice is None:
            return None
        if isinstance(tool_choice, str):
            return tool_choice
        assert isinstance(tool_choice, OpenaiSdkDeepseekNamedToolChoiceConfig)
        return tool_choice.model_dump(mode="python")
