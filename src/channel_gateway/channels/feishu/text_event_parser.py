from collections.abc import Mapping
import json
from typing import Protocol, cast
import lark_oapi as lark # pyright: ignore[reportMissingTypeStubs]

from src.domain.events import UniversalEvent, UniversalEventContent
from src.domain.types import Serializable


class TextEventParser(Protocol):
    """
    事件解析器接口协议 (Duck Typing)。
    所有的渠道事件解析器都必须实现 parse 方法，将原始字典载荷转换为 UniversalEvent。
    """
    def parse(self, payload: object) -> UniversalEvent: ...


class FeishuWebhookTextEventParser:
    """
    飞书 Webhook 模式的事件解析策略。
    负责将 Webhook POST 推送过来的 JSON payload 层层解包并构建出标准的 UniversalEvent。
    此解析器包含副作用：会在执行解析期间依赖 session_context_controller 完成消息去重校验。
    """
    def parse(self, payload: object) -> UniversalEvent:
        payload = cast(Mapping[str, Serializable], payload)
        header = _require_mapping(payload, "header")
        event = _require_mapping(payload, "event")
        message = _require_mapping(event, "message")
        sender = _require_mapping(event, "sender")
        sender_id = _require_mapping(sender, "sender_id")

        message_type = _require_str(message, "message_type")
        
        # 解析被二次序列化的 content 字符串
        content = _require_str(message, "content")
        content_payload = _load_json_dict(content)

        if message_type == "text":
            text = content_payload.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("empty_text")
            contents = (UniversalEventContent(type="text", data=text),)
        elif message_type == "image":
            image_key = content_payload.get("image_key")
            if not isinstance(image_key, str) or not image_key:
                raise ValueError("missing_image_key")
            contents = (UniversalEventContent(type="image", data="", file_id=image_key),)
        else:
            raise ValueError(f"unsupported_message_type: {message_type}")

        timestamp = _parse_timestamp(_require_str(header, "create_time"))
        user_id = _extract_user_id(sender_id)
        chat_id = _optional_str(message, "chat_id")
        
        message_id = _require_str(message, "message_id")

        return UniversalEvent(
            event_id=_require_str(header, "event_id"),
            timestamp=timestamp,
            platform_type="feishu",
            user_id=user_id,
            group_id=chat_id,
            room_id=chat_id,
            message_id=message_id,
            contents=contents,
            raw_event=dict(payload),
            logical_uid=None  # 将由上层网关填充
        )


class FeishuLongConnectionTextEventParser:
    """
    飞书 WebSocket 长连接模式的事件解析策略。
    负责将长连接下发的不带有外层 wrapper 的 JSON payload 直接解析并构建出标准的 UniversalEvent。
    """
    def parse(self, payload: object) -> UniversalEvent:
        assert isinstance(payload, lark.im.v1.P2ImMessageReceiveV1)

        if payload.header is None:
            raise ValueError("missing_header")
        
        if payload.header.event_id is None:
            import secrets
            event_id = secrets.token_urlsafe(32)
        else:
            event_id = payload.header.event_id
        
        if payload.event is None:
            raise ValueError("missing_event")
        
        if payload.event.sender is None:
            raise ValueError("missing_sender")
        
        if payload.event.sender.sender_id is None:
            raise ValueError("missing_sender_id")
        
        if payload.event.sender.sender_id.user_id is None:
            raise ValueError("missing_user_id")
        
        if payload.event.message is None:
            raise ValueError("missing_message")
        
        if payload.event.message.message_id is None:
            raise ValueError("missing_message_id")

        if payload.event.message.content is None:
            raise ValueError("missing_content")
        content_payload = _load_json_dict(payload.event.message.content)
        
        message_type = payload.event.message.message_type
        
        if message_type == "text":
            text = content_payload.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("empty_text")
            contents = (UniversalEventContent(type="text", data=text),)
        elif message_type == "image":
            image_key = content_payload.get("image_key")
            if not isinstance(image_key, str) or not image_key:
                raise ValueError("missing_image_key")
            contents = (UniversalEventContent(type="image", data="", file_id=image_key),)
        else:
            raise ValueError(f"unsupported_message_type: {message_type}")

        return UniversalEvent(
            event_id=event_id,
            timestamp=int(0 if payload.header.create_time is None else payload.header.create_time),
            platform_type="feishu",
            user_id=payload.event.sender.sender_id.user_id,
            group_id=payload.event.message.chat_id,
            room_id=payload.event.message.chat_id,
            message_id=payload.event.message.message_id,
            contents=contents,
            raw_event={"payload": payload},
            logical_uid=None  # 将由上层网关填充
        )

class TextEventParserFactory:
    """
    事件解析器工厂。
    使用策略模式，根据渠道 (channel) 和传输方式 (transport) 返回对应的解析器实例。
    这种设计对未来扩展钉钉、微信等新渠道完全开放。
    """
    _registry: dict[tuple[str, str], TextEventParser] = {
        ("feishu", "webhook"): FeishuWebhookTextEventParser(),
        ("feishu", "long_connection"): FeishuLongConnectionTextEventParser(),
    }

    @classmethod
    def get(cls, channel: str, transport: str) -> TextEventParser:
        """
        获取指定渠道和传输方式的解析器。
        
        Args:
            channel: 渠道名称，例如 "feishu"
            transport: 传输模式，例如 "webhook" 或 "long_connection"
            
        Returns:
            TextEventParser: 对应的解析器实例
            
        Raises:
            ValueError: 若请求的解析器未注册，则抛出异常
        """
        parser = cls._registry.get((channel, transport))
        if parser is None:
            raise ValueError("unsupported_event_parser")
        return parser


def _require_mapping(value: Mapping[str, Serializable], key: str) -> Mapping[str, Serializable]:
    nested = value.get(key)
    if not isinstance(nested, Mapping):
        raise ValueError(f"missing_{key}")
    return nested


def _require_str(value: Mapping[str, Serializable], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise ValueError(f"missing_{key}")
    return item


def _optional_str(value: Mapping[str, Serializable], key: str) -> str | None:
    item = value.get(key)
    if item is None:
        return None
    if not isinstance(item, str):
        raise ValueError(f"invalid_{key}")
    return item


def _parse_timestamp(value: str) -> int:
    try:
        return int(value)
    except ValueError as error:
        raise ValueError("invalid_timestamp") from error


def _extract_user_id(sender_id: Mapping[str, Serializable]) -> str:
    user_id = sender_id.get("open_id")
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("missing_user_id")
    return user_id


def _load_json_dict(value: str) -> dict[str, Serializable]:
    try:
        return cast(dict[str, Serializable], json.loads(value))
    except json.JSONDecodeError as error:
        raise ValueError("invalid_message_content") from error
