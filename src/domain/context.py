from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias, cast
from collections.abc import Mapping

from src.domain.models import (
    AssistantMessage,
    ConversationMessage,
    SystemMessage,
    ToolResultMessage,
    UserMessage,
    deserialize_message,
    serialize_message,
)
from src.domain.types import Serializable

ContextBlockKind: TypeAlias = Literal[
    "message",
    "tool_call",
]

UNASSIGNED_BLOCK_ID = -1

SystemPromptPartSource: TypeAlias = Literal[
    "base_prompt",
    "profile_patch",
    "memory_snippet",
]


@dataclass(frozen=True)
class ContextBudget:
    """模型层最终裁剪预算。

    注意：
    - 该预算只在模型层内部使用。
    - 编排层不再基于此预算主动裁剪上下文。
    """

    max_input_tokens: int
    reserved_output_tokens: int
    trim_ratio: float


@dataclass(frozen=True)
class SystemPromptPart:
    """系统提示词片段。

    该对象只负责记录“片段来源”和“片段正文”。
    由于系统提示词通常会在模型层按目标模型重新合并并重新估算 token，
    因此这里不持有 token_count。
    """

    source: SystemPromptPartSource
    content: str

    def serialize(self) -> Serializable:
        return {
            "source": self.source,
            "content": self.content,
        }

    @classmethod
    def deserialize(cls, data: Serializable) -> "SystemPromptPart":
        assert isinstance(data, Mapping)
        return cls(
            source=cast(SystemPromptPartSource, data.get("source")),
            content=cast(str, data.get("content")),
        )


@dataclass(frozen=True)
class ContextBlock:
    """上下文原子块。

    设计目标：
    1. 让“普通消息”和“工具往返”都能以统一对象落盘。
    2. 让工具请求与工具结果在裁剪时绝不被拆开。
    3. 让存储层与模型层都只面向 block，而不是面向松散消息列表。

    字段约束：
    - `kind == "message"` 时，仅使用 `message`。
    - `kind == "tool_call"` 时，必须同时使用 `request_message` 和 `tool_result_messages`。
    - `token_count` 是整个块的总 token 成本。
    """

    kind: ContextBlockKind
    token_count: int
    block_id: int = UNASSIGNED_BLOCK_ID
    source: str = ""
    trace_id: str = ""
    iteration: int = 0
    message: SystemMessage | UserMessage | AssistantMessage | None = None
    request_message: AssistantMessage | None = None
    tool_result_messages: tuple[ToolResultMessage, ...] = ()
    request_token_count: int = 0
    response_token_count: int = 0

    @classmethod
    def message_block(
        cls,
        *,
        source: str,
        trace_id: str,
        iteration: int,
        message: SystemMessage | UserMessage | AssistantMessage,
        block_id: int = UNASSIGNED_BLOCK_ID,
    ) -> "ContextBlock":
        """构造普通消息块。"""
        return cls(
            block_id=block_id,
            source=source,
            trace_id=trace_id,
            iteration=iteration,
            kind="message",
            message=message,
            token_count=message.token_count,
        )

    @classmethod
    def tool_call_block(
        cls,
        *,
        source: str,
        trace_id: str,
        iteration: int,
        request_message: AssistantMessage,
        tool_result_messages: tuple[ToolResultMessage, ...],
        block_id: int = UNASSIGNED_BLOCK_ID,
    ) -> "ContextBlock":
        """构造工具调用原子块。"""
        response_token_count = sum(message.token_count for message in tool_result_messages)
        return cls(
            block_id=block_id,
            source=source,
            trace_id=trace_id,
            iteration=iteration,
            kind="tool_call",
            request_message=request_message,
            tool_result_messages=tool_result_messages,
            token_count=request_message.token_count + response_token_count,
            request_token_count=request_message.token_count,
            response_token_count=response_token_count,
        )

    @property
    def messages(self) -> tuple[ConversationMessage, ...]:
        """以稳定顺序展开块内消息。

        - 普通消息块只展开一条消息。
        - 工具块展开为 assistant 请求 + tool 结果列表。
        """
        if self.kind == "message":
            assert self.message is not None
            return (self.message,)

        assert self.request_message is not None
        return (self.request_message, *self.tool_result_messages)

    def serialize(self) -> Serializable:
        payload: dict[str, Serializable] = {
            "block_id": self.block_id,
            "source": self.source,
            "trace_id": self.trace_id,
            "iteration": self.iteration,
            "kind": self.kind,
            "token_count": self.token_count,
            "request_token_count": self.request_token_count,
            "response_token_count": self.response_token_count,
        }

        if self.message is not None:
            payload["message"] = serialize_message(self.message)
        if self.request_message is not None:
            payload["request_message"] = serialize_message(self.request_message)
        if self.tool_result_messages:
            payload["tool_result_messages"] = [
                serialize_message(message) for message in self.tool_result_messages
            ]
        return payload

    @classmethod
    def deserialize(cls, data: Serializable) -> "ContextBlock":
        assert isinstance(data, Mapping)
        raw_message = cast(Serializable | None, data.get("message"))
        raw_request_message = cast(Serializable | None, data.get("request_message"))
        raw_tool_results = cast(list[Serializable], data.get("tool_result_messages", []))

        message = None
        if raw_message is not None:
            restored_message = deserialize_message(raw_message)
            assert isinstance(restored_message, (SystemMessage, UserMessage, AssistantMessage))
            message = restored_message

        request_message = None
        if raw_request_message is not None:
            restored_request = deserialize_message(raw_request_message)
            assert isinstance(restored_request, AssistantMessage)
            request_message = restored_request

        tool_result_messages = tuple(
            cast(ToolResultMessage, deserialize_message(raw_tool_result))
            for raw_tool_result in raw_tool_results
        )
        return cls(
            block_id=cast(int, data.get("block_id")),
            source=cast(str, data.get("source")),
            trace_id=cast(str, data.get("trace_id")),
            iteration=cast(int, data.get("iteration")),
            kind=cast(ContextBlockKind, data.get("kind")),
            message=message,
            request_message=request_message,
            tool_result_messages=tool_result_messages,
            token_count=cast(int, data.get("token_count")),
            request_token_count=cast(int, data.get("request_token_count", 0)),
            response_token_count=cast(int, data.get("response_token_count", 0)),
        )

@dataclass(frozen=True)
class ContextLoadRequest:
    """
    上下文加载请求。

    字段说明：
    - `session_id` 用于隔离“会话级上下文”和“运行态状态”。
    - `actor_id` 用于查询“用户级画像/事实”等与主体身份绑定的数据。

    这两个概念在旧实现中曾被混用。引入 `actor_id` 后，可以在不破坏
    现有 session 存储结构的前提下，逐步完成身份与会话职责解耦。
    """
    logic_id: str
    session_id: str
    actor_id: str | None
    include_profile_patch: bool
    include_memory_snippets: bool
    max_loaded_tokens: int = 1_000_000


@dataclass(frozen=True)
class ContextLoadResult:
    """上下文加载结果。"""

    system_parts: tuple[SystemPromptPart, ...]
    history_blocks: tuple[ContextBlock, ...]


@dataclass
class RuntimeMemorySnapshot:
    """运行时内存快照。

    - `history_blocks`：初始化时从存储层载入的已持久化历史。
    - `new_blocks`：本轮执行过程中新增、尚未持久化的上下文块。
    """

    system_parts: list[SystemPromptPart] = field(default_factory=list)
    history_blocks: list[ContextBlock] = field(default_factory=list)
    new_blocks: list[ContextBlock] = field(default_factory=list)
