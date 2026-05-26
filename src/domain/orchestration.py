from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Generic, TypeAlias, TypeVar

import src.qfaos.config as Config
from src.domain.events import UniversalEvent
from src.domain.models import ModelResponse, ToolCallRequest, ToolResultMessage
from src.domain.types import Serializable

T_co = TypeVar("T_co", covariant=True)


@dataclass(frozen=True)
class ExecutionEvent:
    """面向编排执行的统一轻量事件对象。"""

    trace_id: str
    logic_id: str
    channel: Config.Channel
    type: str
    session_id: str
    actor_id: str | None
    payload: str
    raw_event: dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_universal(
        cls,
        event: UniversalEvent,
        *,
        trace_id: str,
        logic_id: str,
        session_id: str,
    ) -> "ExecutionEvent":
        """
        从统一事件构造编排执行事件。

        Args:
            event: 网关层归一化后的统一事件。
            trace_id: 本次请求对应的系统追踪 ID。
            logic_id: 当前业务逻辑 ID。
            session_id: 已由编排入口解析完成的会话分区键。

        设计说明：
        - `session_id` 不再在该方法内部二次猜测。
        - 请求级 ID 与平台级 ID 在这里被一次性显式展开，避免执行层再去猜字段语义。
        """
        first_content = event.contents[0] if event.contents else None
        if first_content and first_content.type == "image":
            event_type = "image_message"
            payload = first_content.file_id or ""
        else:
            event_type = "text_message"
            payload = event.text

        return cls(
            trace_id=trace_id,
            logic_id=logic_id,
            channel=event.platform,
            type=event_type,
            session_id=session_id,
            actor_id=event.actor_id,
            payload=payload,
            raw_event=event.raw_event,
        )

    def serialize(self) -> Serializable:
        return {
            "trace_id": self.trace_id,
            "logic_id": self.logic_id,
            "channel": self.channel.value,
            "type": self.type,
            "session_id": self.session_id,
            "actor_id": self.actor_id,
            "payload": self.payload,
        }


class AgentSignal(StrEnum):
    """执行器返回给 Hub 的轻量语义信号。"""

    FINISH = "finish"
    CONTINUE = "continue"
    ERROR = "error"


@dataclass(frozen=True)
class AgentResult(Generic[T_co]):
    """执行器的结构化返回值。"""

    data: T_co
    signal: AgentSignal = AgentSignal.FINISH
    metadata: dict[str, object] = field(default_factory=dict)


CustomExecutionReturn: TypeAlias = AgentResult[object] | None
HubRouteReturn: TypeAlias = AgentResult[object] | None


ModelExecutionOutput: TypeAlias = ModelResponse


@dataclass(frozen=True)
class ToolExecutionResult:
    """工具执行的结构化输出。"""

    is_ask_ticket: bool
    ticket: str | None
    tool_name: str
    tool_desc: str
    tool_args: Mapping[str, Serializable]
    output: Serializable
    tool_call: ToolCallRequest
    tool_message: ToolResultMessage

    @property
    def tool_call_id(self) -> str | None:
        return self.tool_call.call_id
