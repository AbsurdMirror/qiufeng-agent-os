from collections.abc import Mapping, Sequence
import json
import re
from typing import override, cast

from pydantic import BaseModel, ValidationError

from src.domain.capabilities import CapabilityDescription
from src.domain.types import Serializable
from src.domain.translators.schema_translator import SchemaTranslator
from src.domain.errors import ModelResponseRepairableError
from src.domain.models import ToolCallRequest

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
    ) -> tuple[ToolCallRequest, ...]:
        """
        将 LiteLLM 的工具调用对象列表转换为内部工具调用请求列表。
        """
        if not tool_calls:
            return ()

        allowed = {tool.capability_id: tool for tool in tools}
        parsed_requests: list[ToolCallRequest] = []
        for index, item in enumerate(tool_calls):
            try:
                tool_call = self._parse_tool_invocation(item, tool_index=index)
                capability_id = tool_call.tool_name
                capability = allowed.get(capability_id)
                if capability is None:
                    raise ToolCallValidationError(
                        f"tool_not_allowed:{capability_id}, valid tools: {', '.join(allowed.keys())}",
                        reason_code="tool_not_allowed",
                        tool_name=capability_id,
                        tool_index=index,
                        raw_arguments=json.dumps(tool_call.arguments),
                    )

                # payload 即为解析后的 arguments 字典
                payload = dict(tool_call.arguments)
                
                input_model = capability.input_model
                assert input_model is not None                
                # 使用 capability.input_model 进行强类型校验
                try:
                    _ = SchemaTranslator.validate_payload(input_model, payload)
                except ValidationError as exc:
                    repaired_payload = self._deserialize_json_like_strings_once(payload)
                    if repaired_payload != payload:
                        try:
                            _ = SchemaTranslator.validate_payload(input_model, repaired_payload)
                            self._record(
                                trace_id,
                                "output_parser.tool_call_payload_repaired",
                                {
                                    "tool_name": capability_id,
                                    "tool_index": index,
                                },
                                "DEBUG",
                            )
                            payload = repaired_payload
                        except ValidationError:
                            pass
                    if payload != tool_call.arguments:
                        tool_call = ToolCallRequest(
                            call_id=tool_call.call_id,
                            tool_name=tool_call.tool_name,
                            arguments=payload,
                        )
                    else:
                        raise ToolCallValidationError(
                            f"tool_args_invalid:{capability_id}:{str(exc)}",
                            reason_code="tool_args_invalid",
                            tool_name=capability_id,
                            tool_index=index,
                            raw_arguments=json.dumps(payload),
                        ) from exc
                parsed_requests.append(tool_call)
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
    ) -> ToolCallRequest:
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

        return ToolCallRequest(
            call_id=item.id,
            tool_name=name,
            arguments=arguments,
        )

    def _deserialize_json_like_strings_once(
        self,
        payload: dict[str, Serializable],
    ) -> dict[str, Serializable]:
        """对顶层字段做一次最小容错。

        这里只处理“值本来应是对象/数组，但模型多包了一层 JSON 字符串”的常见错误，
        例如把 ``{"request": {...}}`` 错输出成 ``{"request": "{...}"}``。
        设计上只做一层、只改顶层字段，避免把正常字符串字段过度自动修复。
        """
        repaired: dict[str, Serializable] = {}
        for key, value in payload.items():
            repaired[key] = self._deserialize_json_like_string(value)
        return repaired

    def _deserialize_json_like_string(self, value: Serializable) -> Serializable:
        """若字段值是形如 JSON 对象/数组的字符串，则尝试反序列化一次。"""
        if not isinstance(value, str):
            return value
        text = value.strip()
        if not text or text[0] not in "{[":
            return value
        try:
            parsed = cast(object, json.loads(text))
        except json.JSONDecodeError:
            return value
        if isinstance(parsed, Mapping):
            normalized_mapping: dict[str, Serializable] = {}
            parsed_mapping = cast(Mapping[object, object], parsed)
            for key, item in parsed_mapping.items():
                normalized_mapping[str(key)] = cast(Serializable, item)
            return normalized_mapping
        if isinstance(parsed, list):
            return cast(list[Serializable], parsed)
        return value
