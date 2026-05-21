from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .bootstrap import initialize
    from .contracts import IChannel, SyncEventHandler
    from .exports import ChannelGatewayExports
    from .channels.feishu.long_connection import FeishuLongConnectionChannel
    from .channels.feishu.webhook import FeishuWebhookChannel, FeishuWebhookResult
    from .core.nonebot_runtime import NoneBotRuntime, initialize_nonebot2
    from src.domain.events import UniversalEvent, UniversalEventContent

__all__ = [
    "initialize",
    "IChannel",
    "SyncEventHandler",
    "UniversalEvent",
    "UniversalEventContent",
    "ChannelGatewayExports",
    "FeishuLongConnectionChannel",
    "FeishuWebhookResult",
    "FeishuWebhookChannel",
    "NoneBotRuntime",
    "initialize_nonebot2",
]


def __getattr__(name: str) -> object:
    if name == "initialize":
        from .bootstrap import initialize

        return initialize
    if name in {"IChannel", "SyncEventHandler"}:
        from .contracts import IChannel, SyncEventHandler

        return {"IChannel": IChannel, "SyncEventHandler": SyncEventHandler}[name]
    if name in {"UniversalEvent", "UniversalEventContent"}:
        from src.domain.events import UniversalEvent, UniversalEventContent

        return {
            "UniversalEvent": UniversalEvent,
            "UniversalEventContent": UniversalEventContent,
        }[name]
    if name == "ChannelGatewayExports":
        from .exports import ChannelGatewayExports

        return ChannelGatewayExports
    if name == "FeishuLongConnectionChannel":
        from .channels.feishu.long_connection import FeishuLongConnectionChannel

        return FeishuLongConnectionChannel
    if name in {"FeishuWebhookResult", "FeishuWebhookChannel"}:
        from .channels.feishu.webhook import FeishuWebhookChannel, FeishuWebhookResult

        return {
            "FeishuWebhookResult": FeishuWebhookResult,
            "FeishuWebhookChannel": FeishuWebhookChannel,
        }[name]
    if name in {"NoneBotRuntime", "initialize_nonebot2"}:
        from .core.nonebot_runtime import NoneBotRuntime, initialize_nonebot2

        return {
            "NoneBotRuntime": NoneBotRuntime,
            "initialize_nonebot2": initialize_nonebot2,
        }[name]
    raise AttributeError(f"module 'src.channel_gateway' has no attribute {name!r}")
