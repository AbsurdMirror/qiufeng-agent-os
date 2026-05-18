import queue
import threading
import asyncio
import time
from dataclasses import dataclass
from collections.abc import Mapping
from typing import override, cast, Callable

from src.channel_gateway.contracts import IChannel, SyncEventHandler
from src.channel_gateway.channels.feishu.text_event_parser import (
    require_mapping, require_str, optional_str, parse_timestamp, extract_user_id, load_json_dict
)
from src.domain.events import UniversalEvent, UniversalEventContent
from src.domain.responses import ReplyText, FeishuReplyCard
from src.domain.types import Serializable
import src.qfaos.config as config
from src.observability_hub.exports import ObservabilityHubExports
from src.channel_gateway.channels.feishu.sender import FeishuAsyncSender
from src.channel_gateway.core.nonebot_runtime import NoneBotRuntime

@dataclass(frozen=True)
class FeishuWebhookResult:
    """
    飞书 Webhook 解析结果包装类。
    用于区分当前请求是飞书开放平台的"URL验证挑战"还是真实的"业务消息事件"。
    """
    is_challenge: bool
    challenge: str | None
    event: UniversalEvent | None


class FeishuWebhookChannel(IChannel):
    """
    飞书 Webhook 渠道实现。
    使用队列暂存消息，支持同步处理器。
    """
    settings: config.channel.Feishu
    observability: ObservabilityHubExports
    nonebot2: NoneBotRuntime | None
    _msg_queue: queue.Queue[UniversalEvent]
    sender: FeishuAsyncSender
    _stop_event: threading.Event

    def __init__(self, settings: config.channel.Feishu, observability: ObservabilityHubExports, nonebot2: NoneBotRuntime | None = None):
        self.settings = settings
        self.observability = observability
        self.nonebot2 = nonebot2
        self._msg_queue = queue.Queue()
        self.sender = FeishuAsyncSender(
            app_id=settings.app_id,
            app_secret=settings.app_secret,
            mock_mode=False,
            observability=observability,
        )
        self._stop_event = threading.Event()

    def receive_feishu_webhook(self, payload: Mapping[str, Serializable]) -> FeishuWebhookResult:
        """
        处理飞书 Webhook 推送的顶级入口。
        解析完成后将事件放入队列，供 run 方法中的消费者处理。
        """
        # 优先处理挑战验证
        if payload.get("type") == "url_verification":
            challenge = payload.get("challenge")
            if not isinstance(challenge, str):
                raise ValueError("invalid_challenge")
            return FeishuWebhookResult(is_challenge=True, challenge=challenge, event=None)

        # 解析并入队
        try:
            event = self._parse_payload(payload)
            self._msg_queue.put(event)
            return FeishuWebhookResult(is_challenge=False, challenge=None, event=event)
        except Exception as e:
            self.observability.record("webhook", f"Webhook parse error: {e}", "ERROR")
            return FeishuWebhookResult(is_challenge=False, challenge=None, event=None)

    def _parse_payload(self, payload: Mapping[str, Serializable]) -> UniversalEvent:
        """
        解析原始 Webhook 载荷为 UniversalEvent。
        """
        header = require_mapping(payload, "header")
        event_dict = require_mapping(payload, "event")
        message = require_mapping(event_dict, "message")
        sender = require_mapping(event_dict, "sender")
        sender_id = require_mapping(sender, "sender_id")

        message_type = require_str(message, "message_type")
        content = require_str(message, "content")
        content_payload = load_json_dict(content)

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

        timestamp = parse_timestamp(require_str(header, "create_time"))
        platform_user_id = extract_user_id(sender_id)
        chat_id = optional_str(message, "chat_id")
        conversation_id = chat_id or "no-chat-id"
        event_id = require_str(header, "event_id")
        message_id = require_str(message, "message_id")

        return UniversalEvent(
            timestamp=timestamp,
            platform=config.channel.Channel.Feishu,
            contents=contents,
            raw_event=dict(payload),
            actor_id=platform_user_id + "__::__" + conversation_id + "__::__" + event_id + "__::__" + message_id,
        )

    @override
    def run(self, on_event: SyncEventHandler, observability: ObservabilityHubExports) -> None:
        """
        启动消费者线程并运行 Web 容器。
        """
        def _consumer():
            while not self._stop_event.is_set():
                try:
                    # 阻塞等待消息
                    event = self._msg_queue.get(timeout=1.0)
                    on_event(event)
                    self._msg_queue.task_done()
                except queue.Empty:
                    continue

        t = threading.Thread(target=_consumer, daemon=True)
        t.start()

        if self.nonebot2 and self.nonebot2.initialized and self.nonebot2.driver:
            # Type ignore for nonebot2 driver.run which is often dynamic
            cast(Callable[[], None], self.nonebot2.driver.run)()
        else:
            # 阻塞主线程以保持消费者运行
            try:
                while not self._stop_event.is_set():
                    time.sleep(1)
            except KeyboardInterrupt:
                self._stop_event.set()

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
        payload = event.raw_event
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
