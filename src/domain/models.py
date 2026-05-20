from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol, TypeAlias, cast

from pydantic import BaseModel

from src.domain.capabilities import CapabilityDescription
from src.domain.types import Serializable


MessageKind: TypeAlias = Literal["system", "user", "assistant", "tool"]

@dataclass(frozen=True)
class ToolCallRequest:
    """模型发起的一次工具调用请求。

    该对象只负责表达“模型要调用哪个工具、传什么参数”，
    不掺杂执行层的 CapabilityRequest、metadata 等信息。
    """

    call_id: str
    tool_name: str
    arguments: Mapping[str, Serializable]

    def serialize(self) -> Serializable:
        """序列化为稳定的结构化对象。"""
        return {
            "call_id": self.call_id,
            "tool_name": self.tool_name,
            "arguments": dict(self.arguments),
        }

    @classmethod
    def deserialize(cls, data: Serializable) -> "ToolCallRequest":
        """从可序列化对象恢复工具调用请求。"""
        assert isinstance(data, Mapping)
        raw_arguments = data.get("arguments", {})
        assert isinstance(raw_arguments, Mapping)
        return cls(
            call_id=cast(str, data.get("call_id")),
            tool_name=cast(str, data.get("tool_name")),
            arguments=cast(Mapping[str, Serializable], raw_arguments),
        )

@dataclass(frozen=True)
class SystemMessage:
    """系统消息。

    系统消息只承担“模型行为约束”的职责，因此字段保持最小化：
    - `content`：系统提示词正文
    - `token_count`：按统一估算口径计算出的 token 数
    """

    content: str
    token_count: int
    role: Literal["system"] = field(init=False, default="system")

    def serialize(self) -> Serializable:
        return {
            "message_type": "system",
            "content": self.content,
            "token_count": self.token_count,
        }


@dataclass(frozen=True)
class UserMessage:
    """用户消息。"""

    content: str
    token_count: int
    role: Literal["user"] = field(init=False, default="user")

    def serialize(self) -> Serializable:
        return {
            "message_type": "user",
            "content": self.content,
            "token_count": self.token_count,
        }


@dataclass(frozen=True)
class AssistantMessage:
    """助手消息。

    说明：
    - 当模型直接回答时，`content` 为答案文本，`tool_calls` 为空。
    - 当模型发起工具调用时，`tool_calls` 非空，`content` 可为空或为补充说明。
    - `token_count` 记录“本条 assistant 消息整体”的 token 数，
      已经包含 content 与 tool_calls 的综合成本。
    """

    content: str | None
    token_count: int
    tool_calls: tuple[ToolCallRequest, ...] = ()
    reasoning_content: str | None = None
    role: Literal["assistant"] = field(init=False, default="assistant")

    def serialize(self) -> Serializable:
        return {
            "message_type": "assistant",
            "content": self.content,
            "token_count": self.token_count,
            "tool_calls": [tool_call.serialize() for tool_call in self.tool_calls],
            "reasoning_content": self.reasoning_content,
        }

    @property
    def has_tool_calls(self) -> bool:
        """判断当前助手消息是否包含工具调用。"""
        return bool(self.tool_calls)


@dataclass(frozen=True)
class ToolResultMessage:
    """工具执行结果消息。

    重要语义全部提升为显式字段，不再依赖 metadata：
    - `is_error` / `error_code` / `error_message`
    - `requires_user_approval` / `ticket_id`
    - `output`：工具执行的结构化输出
    """

    call_id: str
    tool_name: str
    content: str
    output: Serializable | None
    is_error: bool
    error_code: str | None
    error_message: str | None
    requires_user_approval: bool
    ticket_id: str | None
    token_count: int
    role: Literal["tool"] = field(init=False, default="tool")

    def serialize(self) -> Serializable:
        return {
            "message_type": "tool",
            "call_id": self.call_id,
            "tool_name": self.tool_name,
            "content": self.content,
            "output": self.output,
            "is_error": self.is_error,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "requires_user_approval": self.requires_user_approval,
            "ticket_id": self.ticket_id,
            "token_count": self.token_count,
        }


ConversationMessage: TypeAlias = SystemMessage | UserMessage | AssistantMessage | ToolResultMessage


class SystemPromptPartLike(Protocol):
    """供 ModelRequest 使用的系统提示词协议。

    这里使用结构化协议而不是直接引用 `SystemPromptPart`，
    目的是打断 `domain.context` 与 `domain.models` 的循环依赖。
    """

    @property
    def source(self) -> str:
        ...

    @property
    def content(self) -> str:
        ...


class ContextBlockLike(Protocol):
    """供 ModelRequest 使用的上下文块协议。"""

    @property
    def block_id(self) -> str:
        ...

    @property
    def kind(self) -> str:
        ...

    @property
    def token_count(self) -> int:
        ...

    @property
    def messages(self) -> tuple[ConversationMessage, ...]:
        ...


def serialize_message(message: ConversationMessage) -> Serializable:
    """统一序列化任意消息对象。"""
    return message.serialize()


def deserialize_message(data: Serializable) -> ConversationMessage:
    """统一反序列化任意消息对象。"""
    assert isinstance(data, Mapping)
    message_type = cast(str, data.get("message_type"))

    if message_type == "system":
        return SystemMessage(
            content=cast(str, data.get("content")),
            token_count=cast(int, data.get("token_count")),
        )
    if message_type == "user":
        return UserMessage(
            content=cast(str, data.get("content")),
            token_count=cast(int, data.get("token_count")),
        )
    if message_type == "assistant":
        raw_tool_calls = cast(list[Serializable], data.get("tool_calls", []))
        return AssistantMessage(
            content=cast(str | None, data.get("content")),
            token_count=cast(int, data.get("token_count")),
            tool_calls=tuple(ToolCallRequest.deserialize(raw) for raw in raw_tool_calls),
            reasoning_content=cast(str | None, data.get("reasoning_content")),
        )
    if message_type == "tool":
        return ToolResultMessage(
            call_id=cast(str, data.get("call_id")),
            tool_name=cast(str, data.get("tool_name")),
            content=cast(str, data.get("content")),
            output=cast(Serializable | None, data.get("output")),
            is_error=cast(bool, data.get("is_error")),
            error_code=cast(str | None, data.get("error_code")),
            error_message=cast(str | None, data.get("error_message")),
            requires_user_approval=cast(bool, data.get("requires_user_approval")),
            ticket_id=cast(str | None, data.get("ticket_id")),
            token_count=cast(int, data.get("token_count")),
        )
    raise ValueError(f"Unsupported message_type: {message_type}")


@dataclass(frozen=True)
class ModelGenerationConfig:
    """模型低频生成参数的统一封装。"""

    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 4096
    output_model: type[BaseModel] | None = None
    max_retries: int = 3


@dataclass(frozen=True, init=False)
class ModelRequest:
    """模型推理请求。

    新设计中，编排层不再把上下文提前裁成扁平消息列表，而是把：
    - `system_parts`
    - `context_blocks`
    原样交给模型层。

    这样模型层才能基于目标模型窗口做最终裁剪，并保证工具请求/响应块不会被拆开。
    """

    trace_id: str
    model_name: str
    system_parts: tuple[SystemPromptPartLike, ...]
    context_blocks: tuple[ContextBlockLike, ...]
    tools: tuple[CapabilityDescription, ...]
    generation_config: ModelGenerationConfig

    def __init__(
        self,
        *,
        trace_id: str,
        model_name: str,
        system_parts: tuple[SystemPromptPartLike, ...],
        context_blocks: tuple[ContextBlockLike, ...],
        tools: tuple[CapabilityDescription, ...] = (),
        generation_config: ModelGenerationConfig | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
        output_model: type[BaseModel] | None = None,
        max_retries: int | None = None,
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
        object.__setattr__(self, "model_name", model_name)
        object.__setattr__(self, "system_parts", system_parts)
        object.__setattr__(self, "context_blocks", context_blocks)
        object.__setattr__(self, "tools", tools)
        object.__setattr__(self, "generation_config", resolved_generation_config)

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
    """模型一次真实调用返回的 usage 统计。"""

    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None

    def to_dict(self) -> dict[str, int | None]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class ModelResponse:
    """模型推理结果。

    新语义约束：
    - `assistant_message` 是模型输出的唯一真源。
    - 文本回答从 `assistant_message.content` 读取。
    - 工具调用从 `assistant_message.tool_calls` 读取。
    - `error_code` / `error_message` 专门表达失败原因，不再复用 `repair_reason`。
    """

    model_name: str
    success: bool
    assistant_message: AssistantMessage | None = None
    finish_reason: str | None = None
    provider_id: str | None = None
    usage: ModelUsage | None = None
    parsed_output: object | None = None
    error_code: str | None = None
    error_message: str | None = None
    raw_response: dict[str, object] = field(default_factory=dict)

    @property
    def tool_calls(self) -> tuple[ToolCallRequest, ...]:
        """返回助手消息中的全部工具调用。"""
        if self.assistant_message is None:
            return ()
        return self.assistant_message.tool_calls
