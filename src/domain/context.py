from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias, cast
from collections.abc import Mapping, Sequence

from src.domain.models import ModelMessage
from src.domain.types import Serializable

JSONScalar: TypeAlias = str | int | float | bool | None
type JSONValue = JSONScalar | list[JSONValue] | dict[str, JSONValue]

ContextBlockKind: TypeAlias = Literal[
    "user_turn",
    "assistant_answer",
    "tool_interaction",
]

SystemPromptPartSource: TypeAlias = Literal[
    "base_prompt",
    "profile_patch",
    "memory_snippet",
]


@dataclass(frozen=True)
class ContextBudget:
    max_input_tokens: int
    reserved_output_tokens: int
    trim_ratio: float


@dataclass(frozen=True)
class SystemPromptPart:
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
    block_id: str
    kind: ContextBlockKind
    messages: tuple[ModelMessage, ...]
    token_count: int

    @classmethod
    def user_block(cls, block_id: str, message: ModelMessage, token_count: int) -> ContextBlock:
        return cls(
            block_id=block_id,
            kind="user_turn",
            messages=(message,),
            token_count=token_count,
        )

    @classmethod
    def assistant_block(cls, block_id: str, message: ModelMessage, token_count: int,
                        tool_messages: Sequence[ModelMessage] = ()) -> ContextBlock:
        return cls(
            block_id=block_id,
            kind="assistant_answer",
            messages=(message, *tool_messages),
            token_count=token_count,
        )

    def serialize(self) -> Serializable:
        return {
            "block_id": self.block_id,
            "kind": self.kind,
            "messages": [msg.serialize() for msg in self.messages],
            "token_count": self.token_count,
        }
    
    @classmethod
    def deserialize(cls, data: Serializable) -> ContextBlock:
        assert isinstance(data, Mapping)
        return cls(
            block_id=cast(str, data.get("block_id")),
            kind=cast(ContextBlockKind, data.get("kind")),
            messages=tuple(ModelMessage.deserialize(msg) for msg in cast(list[Serializable], data.get("messages"))),
            token_count=cast(int, data.get("token_count"))
        )

@dataclass(frozen=True)
class ContextLoadRequest:
    logic_id: str
    session_id: str
    budget: ContextBudget
    include_profile_patch: bool
    include_memory_snippets: bool
    history_block_limit: int


@dataclass(frozen=True)
class ContextLoadResult:
    system_parts: tuple[SystemPromptPart, ...]
    history_blocks: tuple[ContextBlock, ...]


@dataclass(frozen=True)
class RuntimeMemorySnapshot:
    system_parts: tuple[SystemPromptPart, ...] = ()
    history_blocks: tuple[ContextBlock, ...] = ()
