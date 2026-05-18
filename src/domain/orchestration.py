from collections.abc import Mapping
from dataclasses import dataclass, field
import src.qfaos.config as Config

from src.domain.events import UniversalEvent
from src.domain.models import AssistantMessage, ModelResponse, ToolCallRequest, ToolResultMessage
from src.domain.types import Serializable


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

@dataclass(frozen=True)
class ModelExecutionOutput:
    """模型调用的结构化输出。"""

    model_response: ModelResponse
    assistant_message: AssistantMessage | None
    tool_calls: tuple[ToolCallRequest, ...]

    @property
    def is_pytool_call(self) -> bool:
        return bool(self.tool_calls)

    @property
    def tool_call(self) -> ToolCallRequest | None:
        return self.tool_calls[0] if self.tool_calls else None

    @property
    def has_answer_content(self) -> bool:
        return bool(self.response_text)

    @property
    def is_answer(self) -> bool:
        return self.has_answer_content

    @property
    def response(self) -> str | None:
        return self.response_text

    @property
    def response_text(self) -> str | None:
        if self.assistant_message is not None:
            return self.assistant_message.content
        return None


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
