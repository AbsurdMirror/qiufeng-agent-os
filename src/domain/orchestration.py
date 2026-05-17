from dataclasses import dataclass, field

from src.domain.events import UniversalEvent
from src.domain.models import ModelMessage, ModelResponse, ParsedToolCall
from src.domain.types import Serializable


@dataclass(frozen=True)
class ExecutionEvent:
    """面向编排执行的统一轻量事件对象。"""

    channel: str
    type: str
    session_id: str
    payload: str
    raw_event: dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_universal(cls, event: UniversalEvent) -> "ExecutionEvent":
        first_content = event.contents[0] if event.contents else None
        if first_content and first_content.type == "image":
            event_type = "image_message"
            payload = first_content.file_id or ""
        else:
            event_type = "text_message"
            payload = event.text

        session_id = event.logical_uid or event.user_id
        return cls(
            channel="feishu",
            type=event_type,
            session_id=session_id,
            payload=payload,
            raw_event=event.raw_event,
        )


@dataclass(frozen=True)
class ModelExecutionOutput:
    """模型调用的结构化输出。"""

    model_response: ModelResponse
    assistant_message: ModelMessage | None
    tool_calls: tuple[ParsedToolCall, ...]

    @property
    def is_pytool_call(self) -> bool:
        return bool(self.tool_calls)

    @property
    def tool_call(self) -> ParsedToolCall | None:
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
        return self.model_response.content


@dataclass(frozen=True)
class ToolExecutionResult:
    """工具执行的结构化输出。"""

    is_ask_ticket: bool
    ticket: str | None
    tool_name: str
    tool_desc: str
    tool_args: dict[str, Serializable]
    output: Serializable
    tool_call: ParsedToolCall
    tool_message: ModelMessage

    @property
    def tool_call_id(self) -> str | None:
        return self.tool_call.call_id
