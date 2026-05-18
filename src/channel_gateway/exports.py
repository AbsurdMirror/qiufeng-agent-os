from dataclasses import dataclass

from src.channel_gateway.contracts import IChannel, SyncEventHandler
from src.domain.events import UniversalEvent
from src.domain.responses import FeishuReplyCard, ReplyText
from src.channel_gateway.core.nonebot_runtime import NoneBotRuntime
from src.channel_gateway.core.session.context import SessionIdResolver, default_session_id_resolver
import src.qfaos.config as config
from src.observability_hub.exports import ObservabilityHubExports


@dataclass
class ChannelGatewayExports:
    """
    渠道适配层 (Channel Gateway) 的对外导出对象。
    
    包含当前激活的渠道实例、底层运行时状态以及会话解析配置。
    """
    layer: str
    status: str
    active_channel: config.channel.Channel
    channel: IChannel
    nonebot2: NoneBotRuntime | None
    session_id_resolver: SessionIdResolver = default_session_id_resolver

    def register_session_id_resolver(self, resolver: SessionIdResolver):
        """注册自定义的会话 ID 解析器。"""
        self.session_id_resolver = resolver


    def run_channel(
        self,
        on_event: SyncEventHandler,
        observability: ObservabilityHubExports,
    ) -> None:
        """
        启动当前激活的渠道。
        这是一个阻塞调用，通常在主线程或专用线程中运行。
        """
        self.channel.run(on_event, observability)


    async def send_reply(
        self,
        reply: ReplyText | FeishuReplyCard,
        event: UniversalEvent,
        trace_id: str,
    ) -> bool:
        """
        通过当前渠道发送响应消息。
        """
        return await self.channel.send(reply, event, trace_id)

    async def download_image(
        self,
        file_id: str,
        event: UniversalEvent,
        trace_id: str,
    ) -> str:
        """
        通过当前渠道下载图片资源。
        """
        return await self.channel.download_image(file_id, event, trace_id)
