from typing import Protocol, Callable
from src.domain.events import UniversalEvent
from src.domain.responses import FeishuReplyCard, ReplyText
from src.observability_hub.exports import ObservabilityHubExports

SyncEventHandler = Callable[[UniversalEvent], None]

class IChannel(Protocol):
    """
    渠道适配层统一接口协议。
    
    所有接入系统的新渠道（如飞书长连接、Webhook、钉钉等）都必须实现此协议，
    以确保上层应用能以统一的方式启动监听和发送消息。
    """
    
    def run(self, on_event: SyncEventHandler, observability: ObservabilityHubExports) -> None:
        """
        启动并阻塞运行渠道监听器。
        
        Args:
            on_event: 当收到并解析好通用事件时的同步回调函数。
            observability: 观测性中心接口，用于记录日志和指标。
        """
        ...

    async def send(self, reply: ReplyText | FeishuReplyCard, event: UniversalEvent, trace_id: str) -> bool:
        """
        发送响应消息到对应渠道。
        
        Args:
            reply: 要发送的消息内容，可以是 ReplyText 或平台特定的卡片对象。
            event: 触发响应的原始通用事件，用于提取路由信息。
            trace_id: 当前请求的追踪 ID。
            
        Returns:
            bool: 是否发送成功。
        """
        ...

    async def download_image(self, file_id: str, event: UniversalEvent, trace_id: str) -> str:
        """
        从渠道下载图片资源。
        
        Args:
            file_id: 渠道侧的文件/图片唯一标识。
            event: 触发下载请求的原始事件，用于提取消息 ID 等上下文。
            trace_id: 当前请求的追踪 ID。
            
        Returns:
            str: 下载到本地的绝对路径。
        """
        ...
