from collections.abc import Mapping, Sequence
import json
from dataclasses import dataclass, field
from importlib.metadata import version
from importlib.util import find_spec
from typing import cast
from pydantic import BaseModel

from src.model_provider.litellm.litellm_lib import litellm
from src.domain.context import ContextBudget
from src.domain.errors import ModelResponseRepairableError
from src.domain.models import (
    AssistantMessage,
    ConversationMessage,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    SystemMessage,
    UserMessage,
)
from src.domain.capabilities import CapabilityDescription
from src.model_provider.core.output_parser import (
    SchemaValidationError,
    ToolCallValidationError,
    ModelOutputParser,
)
from src.model_provider.core.input_normalizer import (
    build_assistant_message,
    compact_request_messages,
)
from src.observability_hub.exports import ObservabilityHubExports
from src.domain.types import Serializable

LiteLLMRawResponse = litellm.ModelResponse | litellm.CustomStreamWrapper | ModelResponse

@dataclass(frozen=True)
class LiteLLMRuntimeState:
    litellm_installed: bool
    available: bool
    status: str
    reason: str | None = None
    litellm_version: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "litellm_installed": self.litellm_installed,
            "available": self.available,
            "status": self.status,
            "reason": self.reason,
            "litellm_version": self.litellm_version,
            "metadata": dict(self.metadata),
        }


def probe_litellm_runtime() -> LiteLLMRuntimeState:
    litellm_installed = find_spec("litellm") is not None
    if litellm_installed:
        return LiteLLMRuntimeState(
            litellm_installed=True,
            available=True,
            status="ready",
            litellm_version=version("litellm"),
            metadata={"provider": "litellm"},
        )
    return LiteLLMRuntimeState(
        litellm_installed=False,
        available=False,
        status="degraded",
        reason="litellm_dependency_missing",
        litellm_version=None,
        metadata={"provider": "litellm"},
    )

class LiteLLMAdapter:
    """
    LiteLLM 适配器类 (LiteLLM Adapter)
    封装了 ModelRequest 到 LiteLLM Payload 的转换，以及 LiteLLM 响应到 ModelResponse 的归一化。
    """
    _observability: ObservabilityHubExports
    def __init__(
        self,
        observability: ObservabilityHubExports,
        parser: ModelOutputParser | None = None,
    ) -> None:
        self._observability = observability
        self._parser: ModelOutputParser = parser or ModelOutputParser(observability=observability)

    def _record(self, trace_id: str, event: str, payload: Serializable, level: str = "DEBUG") -> None:
        self._observability.record(trace_id, event, payload, level)

    def build_model_response(
        self,
        response_raw: LiteLLMRawResponse,
        *,
        request: ModelRequest,
        output_model: type[BaseModel] | None,
        fallback_model_name: str,
        provider_id: str,
        capture_repair_error: bool = False,
    ) -> ModelResponse | tuple[ModelResponse, ModelResponseRepairableError | None]:
        """
        统一构造 ModelResponse：
        直接根据 response_raw 的类型（dict 或 LiteLLM 对象）提取数据。
        """
        trace_id = request.trace_id

        if isinstance(response_raw, ModelResponse):
            return self._return_build_result(
                response_raw,
                self._derive_repair_error_from_response(response_raw),
                capture_repair_error,
            )

        if isinstance(response_raw, litellm.ModelResponse):
            if not response_raw.choices:
                response = ModelResponse(
                    model_name=fallback_model_name,
                    success=False,
                    finish_reason="error",
                    provider_id=provider_id,
                    error_code="model_response_choices_empty",
                    error_message="model_response_choices_empty",
                    raw_response={"response_raw": str(response_raw)},
                )
                repair_error = SchemaValidationError(
                    reason_code="model_response_choices_empty",
                    invalid_output="",
                    error_text="model_response_choices_empty",
                    schema_name=None,
                )
                return self._return_build_result(response, repair_error, capture_repair_error)

            first_choice = response_raw.choices[0]
            message_obj = first_choice.message
            usage_obj = cast(litellm.Usage, response_raw.usage) # pyright: ignore[reportAttributeAccessIssue]
            model_name = response_raw.model
            assert model_name is not None
            finish_reason = first_choice.finish_reason
            content = self._normalize_message_content(message_obj.content)
            
            # 归一化 usage
            usage = None
            if usage_obj:
                usage = ModelUsage(
                    input_tokens=usage_obj.prompt_tokens,
                    output_tokens=usage_obj.completion_tokens,
                    total_tokens=usage_obj.total_tokens,
                )

            content_effective = "" if content is None else content.strip()

            parsed: object | None = None
            schema_error: SchemaValidationError | None = None

            # 3. 解析 Tool Calls
            tool_calls = ()
            tool_call_candidates = message_obj.tool_calls
            if tool_call_candidates:
                try:
                    parsed_tool_calls = self._parser.convert_litellm_tool_calls(
                        tool_call_candidates, 
                        request.tools,
                        trace_id=trace_id,
                    )
                    tool_calls = tuple(parsed_tool_calls)
                except ToolCallValidationError as exc:
                    raw_tool_calls_text = str(tool_call_candidates)
                    raw_assistant_content_parts: list[str] = []
                    if content:
                        raw_assistant_content_parts.append(content)
                    raw_assistant_content_parts.append(raw_tool_calls_text)
                    raw_assistant_content = "\ntool_calls:\n".join(raw_assistant_content_parts)

                    raw_assistant_message = build_assistant_message(
                        model_name=model_name,
                        content=raw_assistant_content,
                        tool_calls=(),
                        token_estimator=self.estimate_messages_token_count,
                    )

                    sanitized_repair_error = ToolCallValidationError(
                        exc.error_text,
                        reason_code=exc.reason_code,
                        tool_name=exc.tool_name,
                        tool_index=exc.tool_index,
                        raw_arguments=None,
                    )
                    response = ModelResponse(
                        model_name=model_name,
                        success=False,
                        assistant_message=raw_assistant_message,
                        finish_reason="tool_call_error",
                        provider_id=provider_id,
                        usage=usage,
                        error_code="tool_calls_parse_failed",
                        error_message=exc.error_text,
                        raw_response={
                            "response_raw": str(response_raw),
                            "reason": "tool_calls_parse_failed",
                            "tool_error": exc.to_dict(),
                            "raw_tool_calls": raw_tool_calls_text,
                        },
                    )
                    return self._return_build_result(response, sanitized_repair_error, capture_repair_error)
            assistant_message = build_assistant_message(
                model_name=model_name,
                content=content,
                tool_calls=tool_calls,
                token_estimator=self.estimate_messages_token_count,
            )

            if output_model is not None:
                if content_effective:
                    try:
                        parsed = self._parser.parse_message_content(
                            output_model, 
                            content_effective,
                            trace_id=trace_id,
                        )
                    except SchemaValidationError as exc:
                        schema_error = exc
                elif not tool_calls:
                    schema_error = SchemaValidationError(
                        reason_code="model_message_content_empty",
                        invalid_output="",
                        error_text="model_message_content_empty",
                        schema_name=None,
                    )

            # 5. 构造最终响应
            resolved_finish_reason = str(finish_reason) if finish_reason else "stop"
            
            if tool_calls:
                response = ModelResponse(
                    model_name=model_name,
                    success=True,
                    assistant_message=assistant_message,
                    finish_reason=resolved_finish_reason if resolved_finish_reason != "stop" else "tool_calls",
                    provider_id=provider_id,
                    usage=usage,
                    parsed_output=parsed,
                    error_code="assistant_schema_warning" if schema_error is not None else None,
                    error_message=schema_error.error_text if schema_error is not None else None,
                    raw_response={"response_raw": str(response_raw)},
                )
                return self._return_build_result(response, schema_error, capture_repair_error)

            if parsed is not None:
                response = ModelResponse(
                    model_name=model_name,
                    success=True,
                    assistant_message=assistant_message,
                    finish_reason=resolved_finish_reason,
                    provider_id=provider_id,
                    usage=usage,
                    parsed_output=parsed,
                    raw_response={"response_raw": str(response_raw)},
                )
                return self._return_build_result(response, None, capture_repair_error)

            if output_model is not None:
                response = ModelResponse(
                    model_name=model_name,
                    success=False,
                    assistant_message=assistant_message,
                    finish_reason="error",
                    provider_id=provider_id,
                    usage=usage,
                    error_code="schema_validation_failed",
                    error_message=schema_error.error_text if schema_error is not None else "schema_validation_failed",
                    raw_response={"response_raw": str(response_raw)},
                )
                return self._return_build_result(response, schema_error, capture_repair_error)

            if not content_effective:
                repair_error = SchemaValidationError(
                    reason_code="model_message_content_empty",
                    invalid_output="",
                    error_text="model_message_content_empty",
                    schema_name=None,
                )
                response = ModelResponse(
                    model_name=model_name,
                    success=False,
                    assistant_message=assistant_message,
                    finish_reason="error",
                    provider_id=provider_id,
                    usage=usage,
                    error_code="model_message_content_empty",
                    error_message=repair_error.error_text,
                    raw_response={"response_raw": str(response_raw)},
                )
                return self._return_build_result(response, repair_error, capture_repair_error)

            response = ModelResponse(
                model_name=model_name,
                success=True,
                assistant_message=assistant_message,
                finish_reason=resolved_finish_reason,
                provider_id=provider_id,
                usage=usage,
                parsed_output=parsed,
                raw_response={"response_raw": str(response_raw)},
            )
            return self._return_build_result(response, None, capture_repair_error)

        raise NotImplementedError(f"Unsupported response type: {type(response_raw)}")

    def to_litellm_message(self, message: ConversationMessage) -> dict[str, object]:
        """
        将内部消息对象转换为 LiteLLM 兼容字典。
        """
        if isinstance(message, SystemMessage):
            return {"role": message.role, "content": message.content}
        if isinstance(message, UserMessage):
            return {"role": message.role, "content": message.content}
        if isinstance(message, AssistantMessage):
            payload: dict[str, object] = {
                "role": message.role,
                "content": message.content or "",
            }
            if message.tool_calls:
                payload["tool_calls"] = [
                    {
                        "id": tool_call.call_id,
                        "type": "function",
                        "function": {
                            "name": tool_call.tool_name,
                            "arguments": json.dumps(dict(tool_call.arguments), ensure_ascii=False),
                        },
                    }
                    for tool_call in message.tool_calls
                ]
            return payload

        return {
            "role": message.role,
            "content": message.content,
            "tool_call_id": message.call_id,
            "name": message.tool_name,
        }

    def to_litellm_tool(self, tool: CapabilityDescription) -> dict[str, object]:
        capability_id = tool.capability_id
        description = tool.description
        input_schema = tool.input_schema
        return {
            "type": "function",
            "function": {
                "name": capability_id,
                "description": description,
                "parameters": input_schema,
            },
        }

    def _normalize_message_content(self, content: object) -> str | None:
        if content is None:
            return None
        if isinstance(content, str):
            return content
        raise ValueError("model_message_content_must_be_string")

    def _return_build_result(
        self,
        response: ModelResponse,
        repair_error: ModelResponseRepairableError | None,
        capture_repair_error: bool,
    ) -> ModelResponse | tuple[ModelResponse, ModelResponseRepairableError | None]:
        if capture_repair_error:
            return response, repair_error
        return response

    def _derive_repair_error_from_response(
        self,
        response: ModelResponse,
    ) -> ModelResponseRepairableError | None:
        if response.success or response.error_message is None:
            return None
        if response.finish_reason == "tool_call_error":
            return ToolCallValidationError(
                response.error_message,
                reason_code=response.error_code or "tool_call_error",
                raw_arguments=response.assistant_message.content if response.assistant_message is not None else None,
            )
        return SchemaValidationError(
            reason_code=response.error_code or "schema_validation_failed",
            invalid_output=(
                response.assistant_message.content or ""
                if response.assistant_message is not None
                else ""
            ),
            error_text=response.error_message,
            schema_name=None,
        )

    def build_context_budget(
        self,
        model_name: str,
        *,
        max_context_tokens: int | None = None,
        reserved_output_tokens: int = 4096,
        trim_ratio: float = 0.75,
    ) -> ContextBudget:
        """
        根据模型名称和配置构建上下文预算。
        """
        def _resolve_context_window() -> int:
            if isinstance(max_context_tokens, int) and max_context_tokens > 0:
                return max_context_tokens
            try:
                # 尝试从 litellm 获取物理窗口
                entry = cast(object, litellm.model_cost.get(model_name)) # pyright: ignore[reportUnknownMemberType]
                assert isinstance(entry, Mapping)

                value = cast(Mapping[str, object], entry).get("max_tokens")
                if isinstance(value, int) and value > 0:
                    return value
                return 128 * 1024  # 默认 128k
            except Exception:
                return 128 * 1024

        max_input = int(_resolve_context_window() * trim_ratio)
        max_input = max(0, max_input - reserved_output_tokens)

        return ContextBudget(
            max_input_tokens=max_input,
            reserved_output_tokens=reserved_output_tokens,
            trim_ratio=trim_ratio,
        )

    def estimate_messages_token_count(
        self,
        model_name: str,
        messages: Sequence[ConversationMessage],
    ) -> int:
        """
        使用 LiteLLM 统一估算消息 token。
        """
        if not messages:
            return 0
        return litellm.token_counter(  # pyright: ignore[reportUnknownMemberType]
            model=model_name,
            messages=[self.to_litellm_message(message) for message in messages],
        )

    def build_provider_messages(self, request: ModelRequest) -> list[dict[str, object]]:
        """将新的 block 级请求压缩并展开为 provider 消息列表。"""
        budget = self.build_context_budget(
            request.model_name,
            reserved_output_tokens=request.max_tokens,
        )
        compacted_messages = compact_request_messages(
            request,
            budget=budget,
            token_estimator=self.estimate_messages_token_count,
        )
        messages = [self.to_litellm_message(message) for message in compacted_messages]
        self._observability.record(
            request.trace_id,
            "model.completion.build_provider_messages",
            {
                "message_count": len(messages),
                "system_part_count": len(request.system_parts),
                "context_block_count": len(request.context_blocks),
            },
            "DEBUG",
        )
        return messages
