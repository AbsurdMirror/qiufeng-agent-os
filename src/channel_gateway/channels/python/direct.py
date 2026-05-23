import time
import uuid
import threading
from typing import override

from src.channel_gateway.contracts import IChannel, SyncEventHandler
from src.domain.events import UniversalEvent, UniversalEventContent
from src.domain.responses import ReplyText, FeishuReplyCard
from src.observability_hub.exports import ObservabilityHubExports
import src.qfaos.config as config


class DirectChannel(IChannel):
    """
    Python 直接调用渠道实现。
    
    该渠道不监听外部网络端口，而是通过 inject_text 方法手动注入事件。
    主要用于单元测试和自动化脚本。
    """
    
    settings: config.channel.Python
    observability: ObservabilityHubExports
    
    _on_event: SyncEventHandler | None = None
    _replies: list[str]
    _stop_event: threading.Event

    def __init__(self, settings: config.channel.Python, observability: ObservabilityHubExports):
        self.settings = settings
        self.observability = observability
        self._replies = []
        self._stop_event = threading.Event()

    @override
    def run(self, on_event: SyncEventHandler, observability: ObservabilityHubExports) -> None:
        """
        启动渠道并阻塞运行。
        
        对于 DirectChannel，run 只是保存回调并进入阻塞等待状态。
        用户通常需要在另一个线程中调用此方法。
        """
        self._on_event = on_event
        self.observability.record(
            "direct-channel",
            "cg.direct.started",
            {"status": "running"},
            "INFO"
        )
        # 阻塞直到被停止
        _ = self._stop_event.wait()

    def stop(self) -> None:
        """停止渠道运行。"""
        self._stop_event.set()

    @override
    async def send(self, reply: ReplyText | FeishuReplyCard, event: UniversalEvent, trace_id: str) -> bool:
        """发送回复。对于 DirectChannel，回复被捕获到内部列表中。"""
        if isinstance(reply, ReplyText):
            self._replies.append(reply.content)
            return True
        
        # 暂时不支持卡片回复的捕获
        self.observability.record(trace_id, f"Direct channel unsupported reply type: {type(reply)}", "ERROR")
        return False

    @override
    async def download_image(self, file_id: str, event: UniversalEvent, trace_id: str) -> str:
        """Direct 渠道不支持图片下载。"""
        raise NotImplementedError("Direct 渠道不支持图片下载")

    def inject_text(
        self, 
        text: str, 
        user_id: str | None = None, 
        conversation_id: str | None = None
    ) -> list[str]:
        """
        手动注入一个文本事件并返回捕获到的回复。
        
        此方法是同步的，会阻塞直到业务逻辑执行完成（依赖 SimpleOrchestrator.execute 的同步特性）。
        """
        if self._on_event is None:
            raise RuntimeError("DirectChannel 尚未运行，请先调用 run()")

        # 清除之前的回复
        self._replies = []

        # 构造事件
        timestamp_ms = int(time.time() * 1000)
        event_id = f"direct-event-{uuid.uuid4().hex}"
        message_id = f"direct-message-{uuid.uuid4().hex}"
        
        actual_user_id = user_id or self.settings.default_user_id
        actual_conv_id = conversation_id or self.settings.default_conversation_id
        
        # 构造 actor_id，模拟 HttpDebugChannel 的拼接方式
        actor_id = "__::__".join([actual_user_id, actual_conv_id, event_id, message_id])

        event = UniversalEvent(
            timestamp=timestamp_ms,
            platform=config.channel.Channel.Python,
            contents=(UniversalEventContent(type="text", data=text),),
            raw_event={
                "transport": "direct",
                "text": text,
                "user_id": actual_user_id,
                "conversation_id": actual_conv_id,
                "platform_event_id": event_id,
                "platform_message_id": message_id,
            },
            actor_id=actor_id,
        )

        # 触发回调
        self._on_event(event)

        return list(self._replies)
