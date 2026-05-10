from dataclasses import dataclass
from typing import Callable
import lark_oapi as lark # pyright: ignore[reportMissingTypeStubs]

from src.channel_gateway.channels.feishu.text_event_parser import TextEventParserFactory
from src.domain.events import UniversalEvent
from src.qfaos.config import QFAConfig
from src.observability_hub.exports import ObservabilityHubExports


@dataclass(frozen=True)
class FeishuLongConnectionRuntime:
    """
    描述飞书长连接运行时状态的数据类。
    用于在应用启动时，向外暴露底层的 lark_oapi SDK 是否已就绪。
    """
    initialized: bool
    mode: str
    error: str | None


def parse_feishu_long_connection_event(payload: lark.im.v1.P2ImMessageReceiveV1) -> UniversalEvent:
    """
    解析飞书 WebSocket 长连接推送的事件 JSON。
    
    该函数现已作为门面，将实际的解析工作委托给 TextEventParserFactory，
    保持了对外接口兼容性的同时，内部实现了与具体渠道结构的解耦。
    """
    parser = TextEventParserFactory.get(channel="feishu", transport="long_connection")
    return parser.parse(payload)


def run_feishu_long_connection(
    settings: QFAConfig.Channel.Feishu,
    on_text_event: Callable[[UniversalEvent], None],
    observability: ObservabilityHubExports | None = None,
) -> None:
    """
    启动并阻塞运行飞书 WebSocket 客户端。
    
    底层强依赖飞书官方的 `lark_oapi` 库。通过事件调度器 (EventDispatcher)
    注册消息接收回调，当收到消息时，通过工厂解析并抛给上层传入的 `on_text_event` 处理器。
    """
    def _event_handler(payload: lark.im.v1.P2ImMessageReceiveV1) -> None:
        """
        桥接函数：将 lark_oapi 的内部事件对象转换为字典，
        然后使用解析工厂统一解析，并触发上层回调。
        """
        if observability:
            # 在渠道最边缘记录原始事件进入
            # 注意：此时还没有 TraceID，我们生成一个临时的或记录无 ID 的原始日志
            temp_trace_id = observability.trace_id_generator()
            observability.record(
                temp_trace_id,
                {
                    "event": "channel.feishu.raw_event_received",
                    "payload_preview": str(payload)[:1000],
                },
                "INFO",
            )

        from src.channel_gateway.core.session.context import session_context_controller
        import dataclasses

        # 去解析所收到的原始字典数据
        event = parse_feishu_long_connection_event(payload)

        if session_context_controller.is_duplicate(event.message_id):
            return

        event = dataclasses.replace(event, logical_uid=session_context_controller.get_logical_uuid(event.user_id))

        on_text_event(event)

    # 构建飞书事件调度器，注册 V1 版本的消息接收事件
    event_dispatcher = (
        lark.EventDispatcherHandler.builder(
            settings.verify_token or "",
            settings.encrypt_key or "",
        )
        .register_p2_im_message_receive_v1(_event_handler)
        .build()
    )
    
    # 实例化并启动 WebSocket 客户端 (此方法内部会阻塞主线程，目前依赖上层 asyncio.to_thread 进行并发调度)
    ws_client = lark.ws.Client(
        settings.app_id,
        settings.app_secret,
        event_handler=event_dispatcher,
        log_level=lark.LogLevel.INFO,
    )
    ws_client.start()


def initialize_feishu_long_connection() -> FeishuLongConnectionRuntime:
    """
    探测飞书长连接依赖是否满足。
    此方法用于启动前置检查，避免在运行时抛出晦涩的包缺失错误。
    """
    import importlib.util

    if importlib.util.find_spec("lark_oapi") is None:
        return FeishuLongConnectionRuntime(
            initialized=False,
            mode="websocket",
            error="missing_lark_oapi_dependency",
        )
    return FeishuLongConnectionRuntime(
        initialized=True,
        mode="websocket",
        error=None,
    )
