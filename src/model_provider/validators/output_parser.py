from collections.abc import Mapping, Sequence
import json
import re
from typing import override, cast

from pydantic import BaseModel, ValidationError

from src.domain.capabilities import CapabilityDescription, CapabilityRequest
from src.domain.types import Serializable
from src.domain.translators.schema_translator import SchemaTranslator
from src.domain.errors import ModelResponseRepairableError
from src.domain.models import ToolCallFunction, ToolInvocation, ParsedToolCall

from litellm import ChatCompletionMessageToolCall
from src.observability_hub.exports import ObservabilityHubExports


class SchemaValidationError(ModelResponseRepairableError):
    """content 文本解析或 Pydantic 校验失败。"""

    def __init__(
        self,
        *,
        reason_code: str,
        invalid_output: str,
        error_text: str,
        schema_name: str | None,
    ) -> None:
        super().__init__(
            reason_code=reason_code,
            target_label="输出",
            invalid_output=invalid_output,
            error_text=error_text,
        )
        self.schema_name: str | None = schema_name

    @override
    def to_dict(self) -> dict[str, str]:
        result = super().to_dict()
        result["schema_name"] = self.schema_name or ""
        return result


class ToolCallValidationError(ModelResponseRepairableError):
    """tool_calls 解析或有效性校验失败。"""

    def __init__(
        self,
        message: str,
        *,
        reason_code: str,
        tool_name: str | None = None,
        tool_index: int | None = None,
        raw_arguments: str | None = None,
    ) -> None:
        super().__init__(
            reason_code=reason_code,
            target_label="工具调用",
            invalid_output=raw_arguments or "",
            error_text=message,
        )
        self.tool_name: str | None = tool_name
        self.tool_index: int | None = tool_index
        self.raw_arguments: str | None = raw_arguments

    @override
    def to_dict(self) -> dict[str, str]:
        result = super().to_dict()
        result.update(
            {
                "tool_name": self.tool_name or "",
                "tool_index": str(self.tool_index) if self.tool_index is not None else str(None),
                "raw_arguments": self.raw_arguments or "",
            }
        )
        return result


class ModelOutputParser:
    """
    模型输出解析器 (Model Output Parser)
    封装了对模型返回文本的 JSON 解析、Schema 校验以及工具调用解析。
    """
    def __init__(self, observability: ObservabilityHubExports) -> None:
        self._observability: ObservabilityHubExports = observability

    def _record(self, trace_id: str, event: str, payload: object, level: str = "DEBUG") -> None:
        self._observability.record(trace_id, {"event": event, "payload": payload}, level)

    def parse_message_content(
        self,
        model: type[BaseModel],
        content_str: str,
        *,
        trace_id: str,
    ) -> BaseModel:
        """
        解析并校验模型消息中的 content 文本，返回强类型对象。
        """
        try:
            normalized = re.sub(r'^```(?:json)?\s*\n?', '', content_str, flags=re.IGNORECASE)
            normalized = re.sub(r'\n?```\s*$', '', normalized).strip()
            parsed = cast(object, json.loads(normalized))
            
            # 使用 SchemaTranslator 进行统一校验
            return SchemaTranslator.validate_payload(model, parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            self._record(
                trace_id,
                "output_parser.schema_validation_failed",
                {
                    "content": content_str,
                    "error": str(exc),
                    "model": model.__name__,
                },
                "WARNING"
            )
            raise SchemaValidationError(
                reason_code="schema_validation_failed",
                invalid_output=content_str,
                error_text=str(exc),
                schema_name=model.__name__,
            ) from exc

    def convert_litellm_tool_calls(
        self,
        tool_calls: Sequence[ChatCompletionMessageToolCall],
        tools: tuple[CapabilityDescription, ...],
        *,
        trace_id: str,
    ) -> tuple[ParsedToolCall, ...]:
        """
        将 LiteLLM 的工具调用对象列表转换为可执行的 CapabilityRequest 列表。
        """
        if not tool_calls:
            return ()

        allowed = {tool.capability_id: tool for tool in tools}
        parsed_requests: list[ParsedToolCall] = []
        for index, item in enumerate(tool_calls):
            try:
                invocation = self._parse_tool_invocation(item, tool_index=index)
                capability_id = invocation.function.name
                capability = allowed.get(capability_id)
                if capability is None:
                    raise ToolCallValidationError(
                        f"tool_not_allowed:{capability_id}, valid tools: {', '.join(allowed.keys())}",
                        reason_code="tool_not_allowed",
                        tool_name=capability_id,
                        tool_index=index,
                        raw_arguments=json.dumps(invocation.function.arguments),
                    )

                # payload 即为解析后的 arguments 字典
                payload = dict(invocation.function.arguments)
                
                # 使用 capability.input_model 进行强类型校验
                try:
                    assert capability.input_model is not None
                    _ = SchemaTranslator.validate_payload(capability.input_model, payload)
                except (ValidationError, AssertionError) as exc:
                    raise ToolCallValidationError(
                        f"tool_args_invalid:{capability_id}:{str(exc)}",
                        reason_code="tool_args_invalid",
                        tool_name=capability_id,
                        tool_index=index,
                        raw_arguments=json.dumps(payload),
                    ) from exc

                metadata: dict[str, object] = {}
                if invocation.id:
                    metadata["call_id"] = invocation.id

                parsed_requests.append(
                    ParsedToolCall(
                        invocation=invocation,
                        request=CapabilityRequest(
                            capability_id=capability_id,
                            payload=payload,
                            metadata=metadata,
                        ),
                    )
                )
            except ToolCallValidationError as exc:
                self._record(
                    trace_id,
                    "output_parser.tool_call_validation_failed",
                    exc.to_dict(),
                    "WARNING"
                )
                raise
            
        return tuple(parsed_requests)

    def _parse_tool_invocation(
        self,
        item: ChatCompletionMessageToolCall,
        *,
        tool_index: int,
    ) -> ToolInvocation:
        """
        解析并校验单个工具调用对象，将其 arguments 字符串转换为结构化字典。
        """
        function_name = getattr(item.function, "name", None)
        function_arguments_str = getattr(item.function, "arguments", None)

        if not isinstance(function_name, str) or not function_name.strip():
            raise ToolCallValidationError(
                "tool_call_name_missing",
                reason_code="tool_call_name_missing",
                tool_index=tool_index,
            )
        
        name = function_name.strip()

        if not isinstance(function_arguments_str, str):
            raise ToolCallValidationError(
                "tool_call_arguments_must_be_string",
                reason_code="tool_call_arguments_must_be_string",
                tool_name=name,
                tool_index=tool_index,
            )

        # 解析 JSON 参数
        text = function_arguments_str.strip()
        arguments: dict[str, Serializable] = {}
        if text:
            try:
                parsed = cast(object, json.loads(text))
            except json.JSONDecodeError as exc:
                raise ToolCallValidationError(
                    "tool_call_arguments_must_be_valid_json",
                    reason_code="tool_call_arguments_must_be_valid_json",
                    tool_name=name,
                    tool_index=tool_index,
                    raw_arguments=text,
                ) from exc

            if not isinstance(parsed, Mapping):
                raise ToolCallValidationError(
                    "tool_call_arguments_must_be_object",
                    reason_code="tool_call_arguments_must_be_object",
                    tool_name=name,
                    tool_index=tool_index,
                    raw_arguments=text,
                )
            arguments = cast(dict[str, Serializable], parsed)

        return ToolInvocation(
            id=item.id,
            function=ToolCallFunction(
                name=name,
                arguments=arguments,
            ),
            type="function",
        )
