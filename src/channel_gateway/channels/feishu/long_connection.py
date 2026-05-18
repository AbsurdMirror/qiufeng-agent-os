import asyncio
from typing import override, cast
from threading import Lock
import lark_oapi as lark # pyright: ignore[reportMissingTypeStubs]

from src.channel_gateway.contracts import IChannel, SyncEventHandler
from src.channel_gateway.channels.feishu.text_event_parser import (
    load_json_dict,
)
from src.domain.events import UniversalEvent, UniversalEventContent
from src.domain.responses import ReplyText, FeishuReplyCard
import src.qfaos.config as config
from src.observability_hub.exports import ObservabilityHubExports
from src.channel_gateway.channels.feishu.sender import FeishuAsyncSender

# 消息去重: 存储 message_id -> timestamp (ms)
_processed_messages: dict[str, int] = {}
_msg_lock: Lock = Lock()
_deduplication_window_ms: int = 5000

def parse_feishu_long_connection_event(
    payload: lark.im.v1.P2ImMessageReceiveV1
) -> UniversalEvent | bool:
    """
    解析飞书 WebSocket 长连接推送的事件对象。
    """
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
    content_payload = load_json_dict(payload.event.message.content)
    
    # 消息去重
    message_id = payload.event.message.message_id
    with _msg_lock:
        import time
        current_timestamp_ms = int(time.time() * 1000)
        # 清理旧message
        if len(_processed_messages) > 100:
            cutoff_time = current_timestamp_ms - _deduplication_window_ms
            expired_keys = [
                k for k, v in _processed_messages.items()
                if v < cutoff_time
            ]
            for k in expired_keys:
                del _processed_messages[k]
        
        # 检查message
        if message_id in _processed_messages:
            return False

        _processed_messages[message_id] = current_timestamp_ms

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

    platform_user_id = payload.event.sender.sender_id.user_id
    conversation_id = "no-chat-id" if payload.event.message.chat_id is None else payload.event.message.chat_id
    event_id = "no-event-id" if payload.header.event_id is None else payload.header.event_id

    return UniversalEvent(
        timestamp=int(0 if payload.header.create_time is None else payload.header.create_time),
        platform=config.Channel.Feishu,
        contents=contents,
        raw_event={"payload": payload},
        actor_id=platform_user_id + "__::__" + conversation_id + "__::__" + event_id + "__::__" + message_id,
    )


class FeishuLongConnectionChannel(IChannel):
    """
    飞书 WebSocket 长连接渠道实现。
    """
    settings: config.channel.Feishu
    observability: ObservabilityHubExports
    sender: FeishuAsyncSender
    
    def __init__(self, settings: config.channel.Feishu, observability: ObservabilityHubExports):
        self.settings = settings
        self.observability = observability
        self.sender = FeishuAsyncSender(
            app_id=settings.app_id,
            app_secret=settings.app_secret,
            mock_mode=False,
            observability=observability,
        )

    @override
    def run(self, on_event: SyncEventHandler, observability: ObservabilityHubExports) -> None:
        """
        启动并阻塞运行飞书 WebSocket 客户端。
        """
        def _event_handler(payload: lark.im.v1.P2ImMessageReceiveV1) -> None:
            temp_trace_id = observability.trace_id_generator()
            observability.record(
                temp_trace_id,
                {
                    "event": "channel.feishu.raw_event_received",
                    "payload_preview": str(payload)[:1000],
                },
                "INFO",
            )

            event = parse_feishu_long_connection_event(payload)

            if isinstance(event, bool):
                assert event is False
                return

            on_event(event)

        # 构建飞书事件调度器，注册 V1 版本的消息接收事件
        event_dispatcher = (
            lark.EventDispatcherHandler.builder(
                self.settings.verify_token or "",
                self.settings.encrypt_key or "",
            )
            .register_p2_im_message_receive_v1(_event_handler)
            .build()
        )
        
        # 实例化并启动 WebSocket 客户端
        ws_client = lark.ws.Client(
            self.settings.app_id,
            self.settings.app_secret,
            event_handler=event_dispatcher,
            log_level=lark.LogLevel.INFO,
        )
        ws_client.start()

    @override
    async def send(self, reply: ReplyText | FeishuReplyCard, event: UniversalEvent, trace_id: str) -> bool:
        """
        同步发送消息，内部桥接异步发送器。
        """
        if isinstance(reply, ReplyText):
            return asyncio.run(self.sender.send_text_reply(reply, event, trace_id))
        
        return asyncio.run(self.sender.send_feishu_card_reply(reply, event, trace_id))

    @override
    async def download_image(self, file_id: str, event: UniversalEvent, trace_id: str) -> str:
        """从飞书下载图片资源。"""
        # 从 raw_event 中提取 platform_message_id
        payload = cast(dict[str, object], event.raw_event.get("payload", {}))
        event_dict = cast(dict[str, object], payload.get("event", {}))
        message_dict = cast(dict[str, object], event_dict.get("message", {}))
        platform_message_id = cast(str | None, message_dict.get("message_id"))

        if not platform_message_id:
            raise ValueError("无法从事件中提取 platform_message_id，下载图片失败")

        return await self.sender.download_image(
            trace_id=trace_id,
            platform_message_id=platform_message_id,
            file_key=file_id,
        )
