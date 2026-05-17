from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
import json
from typing import Literal, TypeAlias, cast
from pydantic import BaseModel

from src.domain.capabilities import CapabilityDescription, CapabilityRequest
from src.domain.types import Serializable


ModelMessageRole: TypeAlias = Literal["system", "user", "assistant", "tool"]

@dataclass(frozen=True)
class ToolCallFunction:
    name: str
    arguments: Mapping[str, Serializable]

    def serialize(self) -> Serializable:
        res = {
            "name": self.name,
            "arguments": json.dumps(self.arguments, ensure_ascii=False),
        }
        print("ToolCallFunction serialize: ", res)
        return res

    @classmethod
    def deserialize(cls, data: Serializable) -> "ToolCallFunction":
        assert isinstance(data, Mapping)
        return cls(
            name=cast(str, data.get("name")),
            arguments=cast(Mapping[str, Serializable], data.get("arguments")),
        )

@dataclass(frozen=True)
class ToolInvocation:
    id: str
    function: ToolCallFunction
    type: Literal["function"] = "function"

    def serialize(self) -> Serializable:
        res =  {
            "id": self.id,
            "type": self.type,
            "function": self.function.serialize(),
        }
        print("ToolInvocation serialize: ", res)
        return res

    @classmethod
    def deserialize(cls, data: Serializable) -> "ToolInvocation":
        assert isinstance(data, Mapping)
        return cls(
            id=cast(str, data.get("id")),
            type=cast(Literal["function"], data.get("type")),
            function=ToolCallFunction.deserialize(data.get("function"))
        )

@dataclass(frozen=True)
class ParsedToolCall:
    invocation: ToolInvocation
    request: CapabilityRequest

    @property
    def call_id(self) -> str | None:
        return self.invocation.id

    @property
    def capability_id(self) -> str:
        return self.request.capability_id

    @property
    def tool_name(self) -> str:
        return self.invocation.function.name

    @property
    def payload(self) -> dict[str, Serializable]:
        return self.request.payload

    @property
    def metadata(self) -> dict[str, object]:
        return self.request.metadata


@dataclass(frozen=True)
class ModelGenerationConfig:
    """模型低频生成参数的统一封装。"""

    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 4096
    output_model: type[BaseModel] | None = None
    max_retries: int = 3


@dataclass(frozen=True)
class ModelMessage:
    """
    模型对话消息的标准结构。
    
    Attributes:
        role: 角色标识（如 "system", "user", "assistant"）。
        content: 消息内容载荷。
    """
    role: ModelMessageRole
    content: str | None
    tool_calls: tuple[ToolInvocation, ...] = ()
    tool_call_id: str | None = None
    tool_name: str | None = None
    tool_call_out: Serializable | None = None
    metadata: dict[str, Serializable] = field(default_factory=dict)

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)

    @property
    def is_tool_message(self) -> bool:
        return self.role == "tool"

    @classmethod
    def tool_out_message(
        cls,
        tool_call: ParsedToolCall,
        output: Serializable,
    ) -> ModelMessage:
        return ModelMessage(
            role="tool",
            content=json.dumps(output, ensure_ascii=False),
            tool_call_id=tool_call.call_id,
            tool_name=tool_call.tool_name,
            tool_call_out=output,
        )


    def serialize(self) -> Serializable:
        return {
            "role": self.role,
            "content":  "" if self.content is None else self.content,
            "tool_calls": [call.serialize() for call in self.tool_calls],
            "tool_call_id": "" if self.tool_call_id is None else self.tool_call_id,
            "tool_name": self.tool_name,
            "tool_call_out":  "" if self.tool_call_out is None else self.tool_call_out,
            "metadata": self.metadata,
        }
    
    @classmethod
    def deserialize(cls, data: Serializable) -> ModelMessage:
        assert isinstance(data, Mapping)
        return cls(
            role=cast(ModelMessageRole, data.get("role")),
            content=cast(str, data.get("content")),
            tool_calls=tuple(ToolInvocation.deserialize(call) for call in cast(list[Serializable], data.get("tool_calls"))),
            tool_call_id=cast(str, data.get("tool_call_id")),
            tool_name=cast(str, data.get("tool_name")),
            tool_call_out= cast(Serializable, data.get("tool_call_out")),
            metadata=cast(dict[str, Serializable], data.get("metadata")),
        )

@dataclass(frozen=True)
class ModelToolResultMessage:
    """工具执行结果的一等领域模型。"""

    tool_call_id: str
    tool_name: str
    content: str
    tool_call_out: Serializable | None = None
    metadata: dict[str, Serializable] = field(default_factory=dict)

    def to_model_message(self) -> ModelMessage:
        return ModelMessage(
            role="tool",
            content=self.content,
            tool_call_id=self.tool_call_id,
            tool_name=self.tool_name,
            tool_call_out=self.tool_call_out,
            metadata=self.metadata,
        )


@dataclass(frozen=True, init=False)
class ModelRequest:
    """
    模型推理请求的统一输入参数模型。
    
    设计意图：
    将各个供应商（如 OpenAI, Minimax）繁杂的特定参数统一抽象，
    供上层编排引擎以标准化的方式发起推理请求。
    """
    trace_id: str
    messages: tuple[ModelMessage, ...]
    model_name: str | None = None
    model_tag: str | None = None
    tools: tuple[CapabilityDescription, ...] = ()
    generation_config: ModelGenerationConfig = field(default_factory=ModelGenerationConfig)
    metadata: dict[str, object] = field(default_factory=dict)

    def __init__(
        self,
        *,
        trace_id: str,
        messages: tuple[ModelMessage, ...],
        model_name: str | None = None,
        model_tag: str | None = None,
        tools: tuple[CapabilityDescription, ...] = (),
        generation_config: ModelGenerationConfig | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
        output_model: type[BaseModel] | None = None,
        max_retries: int | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        resolved_generation_config = generation_config or ModelGenerationConfig()
        resolved_generation_config = replace(
            resolved_generation_config,
            temperature=temperature if temperature is not None else resolved_generation_config.temperature,
            top_p=top_p if top_p is not None else resolved_generation_config.top_p,
            max_tokens=max_tokens if max_tokens is not None else resolved_generation_config.max_tokens,
            output_model=output_model if output_model is not None else resolved_generation_config.output_model,
            max_retries=max_retries if max_retries is not None else resolved_generation_config.max_retries,
        )
        object.__setattr__(self, "trace_id", trace_id)
        object.__setattr__(self, "messages", messages)
        object.__setattr__(self, "model_name", model_name)
        object.__setattr__(self, "model_tag", model_tag)
        object.__setattr__(self, "tools", tools)
        object.__setattr__(self, "generation_config", resolved_generation_config)
        object.__setattr__(self, "metadata", dict(metadata or {}))

    @property
    def temperature(self) -> float:
        return self.generation_config.temperature

    @property
    def top_p(self) -> float:
        return self.generation_config.top_p

    @property
    def max_tokens(self) -> int:
        return self.generation_config.max_tokens

    @property
    def output_model(self) -> type[BaseModel] | None:
        return self.generation_config.output_model

    @property
    def max_retries(self) -> int:
        return self.generation_config.max_retries


@dataclass(frozen=True)
class ModelUsage:
    """模型推理的 Token 消耗统计"""
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None

    def to_dict(self) -> dict[str, int | None]:
        """将 Usage 转换为字典格式"""
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class ModelResponse:
    """
    模型推理结果的统一输出模型。
    
    Attributes:
        model_name: 实际提供服务的模型名称。
        content: 模型返回的文本结果。
        finish_reason: 推理停止的原因（如 "stop", "length"）。
        provider_id: 底层供应商标识（如 "openai", "in_memory"）。
        usage: 此次推理的 Token 消耗量。
        raw: 供应商返回的原始 JSON 数据，用于 Debug 和兜底。
    """
    model_name: str
    content: str | None
    success: bool = True
    finish_reason: str | None = None
    provider_id: str | None = None
    usage: ModelUsage | None = None
    parsed: object | None = None
    tool_calls: tuple[ParsedToolCall, ...] = ()
    message: ModelMessage | None = None
    repair_reason: str | None = None
    raw: dict[str, object] = field(default_factory=dict)

    @property
    def assistant_message(self) -> ModelMessage | None:
        return self.message

    @property
    def tool_invocations(self) -> tuple[ToolInvocation, ...]:
        return tuple(item.invocation for item in self.tool_calls)
