import json
import tiktoken
from collections.abc import Sequence
from typing import cast, TYPE_CHECKING
from pydantic import BaseModel

from src.domain.context import ContextBudget
from src.domain.models import (
    AssistantMessage,
    ConversationMessage,
    ModelRequest,
    ModelResponse,
    ModelUsage,
    SystemMessage,
    ToolCallRequest,
    UserMessage,
)
from src.domain.capabilities import CapabilityDescription
from src.domain.errors import ModelResponseRepairableError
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

if TYPE_CHECKING:
    from openai.types.chat import ChatCompletion, ChatCompletionMessageToolCall

class OpenAIAdapter:
    """
    OpenAI SDK 适配器类 (OpenAI Adapter)
    负责 ModelRequest 到 OpenAI Payload 的转换，以及 ChatCompletion 响应到 ModelResponse 的归一化。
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

    def _read_message_extra_str(self, message_obj: object, field_name: str) -> str | None:
        direct_value = getattr(message_obj, field_name, None)
        if isinstance(direct_value, str):
            return direct_value

        model_extra = getattr(message_obj, "model_extra", None)
        if isinstance(model_extra, dict):
            typed_model_extra = cast(dict[str, object], model_extra)
            extra_value = typed_model_extra.get(field_name)
            if isinstance(extra_value, str):
                return extra_value

        if isinstance(message_obj, BaseModel):
            dumped_message = cast(dict[str, object], message_obj.model_dump(mode="python", exclude_none=False))
            dump_value = dumped_message.get(field_name)
            if isinstance(dump_value, str):
                return dump_value

        return None

    def to_openai_payload(self, request: ModelRequest) -> dict[str, object]:
        """将 ModelRequest 转换为 OpenAI SDK 兼容的 payload 字典。"""
        messages = self.build_provider_messages(request)
        
        payload: dict[str, object] = {
            "model": request.model_name,
            "messages": messages,
        }

        if request.tools:
            payload["tools"] = [self.to_openai_tool(tool) for tool in request.tools]

        if request.generation_config:
            payload["temperature"] = request.generation_config.temperature
            payload["max_tokens"] = request.generation_config.max_tokens
            payload["top_p"] = request.generation_config.top_p

        # 结构化输出支持
        if request.output_model is not None:
            # OpenAI 支持 json_schema 模式
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.output_model.__name__,
                    "strict": True,
                    "schema": request.output_model.model_json_schema(),
                }
            }

        return payload

    def build_model_response(
        self,
        response_raw: "ChatCompletion",
        *,
        request: ModelRequest,
        output_model: type[BaseModel] | None,
        fallback_model_name: str,
        provider_id: str,
        capture_repair_error: bool = False,
    ) -> ModelResponse | tuple[ModelResponse, ModelResponseRepairableError | None]:
        """将 OpenAI SDK 的 ChatCompletion 归一化为 ModelResponse。"""
        trace_id = request.trace_id
        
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
        usage_obj = response_raw.usage
        model_name = response_raw.model
        finish_reason = first_choice.finish_reason
        content = message_obj.content
        reasoning_content = self._read_message_extra_str(message_obj, "reasoning_content")
        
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

        # 解析 Tool Calls
        tool_calls: tuple[ToolCallRequest, ...] = ()
        if message_obj.tool_calls:
            try:
                # 转换 OpenAI 的 tool_calls 为内部格式
                internal_tool_calls: list[ToolCallRequest] = []
                for tc in message_obj.tool_calls:
                    # 显式转换类型以满足 pyright
                    tc_typed = cast("ChatCompletionMessageToolCall", tc)
                    internal_tool_calls.append(ToolCallRequest(
                        call_id=tc_typed.id,
                        tool_name=tc_typed.function.name,
                        arguments=cast(dict[str, Serializable], json.loads(tc_typed.function.arguments)),
                    ))
                
                tool_calls = tuple(internal_tool_calls)
            except Exception as exc:
                sanitized_repair_error = ToolCallValidationError(
                    str(exc),
                    reason_code="tool_calls_parse_failed",
                )
                response = ModelResponse(
                    model_name=model_name,
                    success=False,
                    finish_reason="tool_call_error",
                    provider_id=provider_id,
                    usage=usage,
                    error_code="tool_calls_parse_failed",
                    error_message=str(exc),
                    raw_response={"response_raw": str(response_raw)},
                )
                return self._return_build_result(response, sanitized_repair_error, capture_repair_error)

        assistant_message = build_assistant_message(
            model_name=model_name,
            content=content,
            tool_calls=tool_calls,
            reasoning_content=reasoning_content,
            token_estimator=self.estimate_messages_token_count,
        )

        # 解析结构化输出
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

        resolved_finish_reason = str(finish_reason) if finish_reason else "stop"
        
        if tool_calls:
            response = ModelResponse(
                model_name=model_name,
                success=True,
                assistant_message=assistant_message,
                finish_reason="tool_calls" if resolved_finish_reason == "stop" else resolved_finish_reason,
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

        response = ModelResponse(
            model_name=model_name,
            success=True,
            assistant_message=assistant_message,
            finish_reason=resolved_finish_reason,
            provider_id=provider_id,
            usage=usage,
            raw_response={"response_raw": str(response_raw)},
        )
        return self._return_build_result(response, None, capture_repair_error)

    def build_context_budget(
        self,
        _model_name: str,
        *,
        max_context_tokens: int | None = None,
        reserved_output_tokens: int = 4096,
        trim_ratio: float = 0.75,
    ) -> ContextBudget:
        """根据配置构建 OpenAI 上下文预算。"""
        # 如果未指定窗口，OpenAI 现代模型默认 128k
        window = max_context_tokens if max_context_tokens else 128 * 1024
        max_input = int(window * trim_ratio)
        max_input = max(0, max_input - reserved_output_tokens)
        
        return ContextBudget(
            max_input_tokens=max_input,
            reserved_output_tokens=reserved_output_tokens,
            trim_ratio=trim_ratio,
        )

    def estimate_messages_token_count(
        self,
        _model_name: str,
        messages: Sequence[ConversationMessage],
    ) -> int:
        """估算消息 Token 数。优先尝试使用 tiktoken。"""
        if not messages:
            return 0
            
        try:
            try:
                encoding = tiktoken.encoding_for_model(_model_name)
            except KeyError:
                encoding = tiktoken.get_encoding("cl100k_base")
            
            total = 0
            for msg in messages:
                # 简单估算：role + content
                total += len(encoding.encode(msg.role))
                if msg.content:
                    total += len(encoding.encode(msg.content))
                if isinstance(msg, AssistantMessage):
                    if msg.reasoning_content:
                        total += len(encoding.encode(msg.reasoning_content))
                    if msg.tool_calls:
                        for tc in msg.tool_calls:
                            total += len(encoding.encode(tc.tool_name))
                            total += len(encoding.encode(json.dumps(dict(tc.arguments))))
            return total
        except Exception:
            # 极简回退：按字符数估算 (约 4 字符 1 token)
            total_chars = 0
            for msg in messages:
                total_chars += len(msg.role)
                if msg.content:
                    total_chars += len(msg.content)
                if isinstance(msg, AssistantMessage) and msg.reasoning_content:
                    total_chars += len(msg.reasoning_content)
            return total_chars // 4

    def build_provider_messages(
        self, 
        request: ModelRequest,
        budget: ContextBudget | None = None,
    ) -> list[dict[str, object]]:
        """将 ModelRequest 中的 block 消息压缩并转换为 OpenAI 消息字典。"""
        if budget is None:
            budget = self.build_context_budget(
                request.model_name,
                reserved_output_tokens=request.max_tokens,
            )
            
        compacted_messages = compact_request_messages(
            request,
            budget=budget,
            token_estimator=self.estimate_messages_token_count,
        )
        messages = [self.to_openai_message(message) for message in compacted_messages]
        return messages

    def to_openai_message(self, message: ConversationMessage) -> dict[str, object]:
        """将内部消息对象转换为 OpenAI 兼容字典。"""
        if isinstance(message, SystemMessage):
            return {"role": message.role, "content": message.content}
        if isinstance(message, UserMessage):
            return {"role": message.role, "content": message.content}
        if isinstance(message, AssistantMessage):
            payload: dict[str, object] = {
                "role": message.role,
                "content": message.content or "",
            }
            if message.reasoning_content:
                payload["reasoning_content"] = message.reasoning_content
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

    def to_openai_tool(self, tool: CapabilityDescription) -> dict[str, object]:
        """将 CapabilityDescription 转换为 OpenAI Tool 定义。"""
        return {
            "type": "function",
            "function": {
                "name": tool.capability_id,
                "description": tool.description,
                "parameters": tool.input_schema,
            },
        }

    def _return_build_result(
        self,
        response: ModelResponse,
        repair_error: ModelResponseRepairableError | None,
        capture_repair_error: bool,
    ) -> ModelResponse | tuple[ModelResponse, ModelResponseRepairableError | None]:
        if capture_repair_error:
            return response, repair_error
        return response
