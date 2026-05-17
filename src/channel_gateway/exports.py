from collections.abc import Callable, Mapping
from dataclasses import dataclass
import lark_oapi as lark # pyright: ignore[reportMissingTypeStubs]

from src.domain.events import UniversalEvent
from src.domain.types import Serializable
from src.channel_gateway.channels.feishu.webhook import FeishuWebhookResult
from src.channel_gateway.channels.feishu.sender import FeishuAsyncSender
from src.channel_gateway.core.nonebot_runtime import NoneBotRuntime
from src.channel_gateway.core.session.context import SessionContextController
import src.qfaos.config as config
from src.observability_hub.exports import ObservabilityHubExports

@dataclass(frozen=True)
class ChannelGatewayExports:
    layer: str
    status: str
    nonebot2: NoneBotRuntime
    feishu_long_connection_parser: Callable[[lark.im.v1.P2ImMessageReceiveV1], UniversalEvent]
    run_feishu_long_connection: Callable[
        [config.channel.Feishu, Callable[[UniversalEvent], None], ObservabilityHubExports],
        None,
    ]
    feishu_webhook_entry: Callable[[dict[str, Mapping[str, Serializable]]], FeishuWebhookResult]
    feishu_sender: FeishuAsyncSender
    session_context: SessionContextController
