import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import Mapping
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Annotated, cast, override

from aiohttp import web
from pydantic import BaseModel, Field, ValidationError

from src.channel_gateway.contracts import IChannel, SyncEventHandler
from src.domain.events import UniversalEvent, UniversalEventContent
from src.domain.responses import ReplyText, FeishuReplyCard
from src.observability_hub.exports import ObservabilityHubExports
import src.qfaos.config as config


class HTTPDebugRequest(BaseModel):
    """本地 HTTP 调试消息请求体。"""

    text: Annotated[str, Field(min_length=1, description="要发送给 Agent 的文本内容")]
    user_id: Annotated[str | None, Field(default=None, description="调试用户 ID")] = None
    session_id: Annotated[str | None, Field(default=None, description="显式会话 ID")] = None
    conversation_id: Annotated[str | None, Field(default=None, description="调试会话容器 ID")] = None


@dataclass
class HttpDebugRequestState:
    """单次 HTTP 调试请求的临时响应缓冲。"""

    event_id: str
    messages: list[str] = field(default_factory=list)
    trace_id: str | None = None
    session_id: str | None = None


_current_request_state: ContextVar[HttpDebugRequestState | None] = ContextVar(
    "http_debug_request_state",
    default=None,
)


def activate_http_debug_request(event_id: str) -> Token[HttpDebugRequestState | None]:
    """为当前协程绑定一个独立的 HTTP 调试请求上下文。"""

    return _current_request_state.set(HttpDebugRequestState(event_id=event_id))


def reset_http_debug_request(token: Token[HttpDebugRequestState | None]) -> None:
    """清理当前协程绑定的 HTTP 调试请求上下文。"""

    _current_request_state.reset(token)


def get_current_http_debug_request() -> HttpDebugRequestState:
    """获取当前协程绑定的 HTTP 调试请求上下文。"""

    state = _current_request_state.get()
    if state is None:
        raise RuntimeError("当前没有激活的 HTTP 调试请求上下文")
    return state


def build_http_universal_event(
    payload: HTTPDebugRequest,
    *,
    default_user_id: str,
) -> UniversalEvent:
    """将本地 HTTP 调试请求构造成统一事件。"""

    timestamp_ms = int(time.time() * 1000)
    event_id = f"http-event-{uuid.uuid4().hex}"
    message_id = f"http-message-{uuid.uuid4().hex}"
    platform_user_id = ((payload.session_id or "default-session") + "__::__" + (payload.user_id or default_user_id)).strip()
    conversation_id = payload.conversation_id or payload.session_id or "no-chat-id"

    return UniversalEvent(
        timestamp=timestamp_ms,
        platform=config.channel.Channel.HTTP,
        contents=(UniversalEventContent(type="text", data=payload.text),),
        raw_event={
            "transport": "http_debug",
            "text": payload.text,
            "user_id": payload.user_id,
            "session_id": payload.session_id,
            "conversation_id": payload.conversation_id,
            "platform_user_id": platform_user_id,
            "platform_event_id": event_id,
            "platform_message_id": message_id,
        },
        actor_id=platform_user_id + "__::__" + conversation_id + "__::__" + event_id + "__::__" + message_id,
    )


class HttpDebugSender:
    """本地 HTTP 调试发送器，将回复写回当前请求缓冲区。"""

    async def send_text_reply(
        self,
        reply: ReplyText,
        event: UniversalEvent,
        trace_id: str,
    ) -> bool:
        state = get_current_http_debug_request()
        state.messages.append(reply.content)
        if state.trace_id is None:
            state.trace_id = trace_id
        if state.session_id is None:
            # 从 raw_event 中提取 platform_user_id 并获取 session 部分
            platform_user_id = cast(str, event.raw_event.get("platform_user_id", ""))
            state.session_id = platform_user_id.split("__::__")[0]
        return True

    def attach_execution_metadata(self, *, trace_id: str, session_id: str) -> None:
        """补齐当前请求的执行元信息，供 HTTP 响应体直接返回。"""

        state = get_current_http_debug_request()
        state.trace_id = trace_id
        state.session_id = session_id


class HttpDebugChannel(IChannel):
    """
    本地 HTTP 调试渠道实现。
    """
    settings: config.channel.HTTP
    observability: ObservabilityHubExports
    sender: HttpDebugSender

    def __init__(self, settings: config.channel.HTTP, observability: ObservabilityHubExports):
        self.settings = settings
        self.observability = observability
        self.sender = HttpDebugSender()

    @override
    def run(self, on_event: SyncEventHandler, observability: ObservabilityHubExports) -> None:
        """启动并阻塞运行本地 HTTP 调试服务。"""

        async def _serve() -> None:
            app = web.Application()

            async def _handle_send(request: web.Request) -> web.StreamResponse:
                try:
                    raw_payload = cast(Mapping[str, object], await request.json())
                    payload = HTTPDebugRequest.model_validate(raw_payload)
                except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                    return web.json_response(
                        {"ok": False, "error": f"invalid_request: {exc}"},
                        status=400,
                    )

                event = build_http_universal_event(payload, default_user_id=self.settings.default_user_id)
                token = activate_http_debug_request(cast(str, event.raw_event["platform_event_id"]))
                try:
                    # 在线程中运行同步的 on_event 处理器
                    await asyncio.wait_for(
                        asyncio.to_thread(on_event, event),
                        timeout=self.settings.request_timeout_seconds,
                    )
                    state = get_current_http_debug_request()
                    return web.json_response(
                        {
                            "ok": True,
                            "trace_id": state.trace_id,
                            "session_id": state.session_id,
                            "messages": list(state.messages),
                            "message_count": len(state.messages),
                            "event_id": state.event_id,
                            "debug": {"channel": config.channel.Channel.HTTP.value},
                        }
                    )
                except TimeoutError:
                    self.observability.record(
                        "http-debug",
                        {
                            "event": "cg.http.timeout",
                            "event_id": cast(str, event.raw_event["platform_event_id"]),
                            "route": self.settings.route,
                        },
                        "ERROR",
                    )
                    return web.json_response(
                        {
                            "ok": False,
                            "error": "request_timeout",
                            "event_id": cast(str, event.raw_event["platform_event_id"]),
                        },
                        status=504,
                    )
                except Exception as exc:  # noqa: BLE001
                    state = get_current_http_debug_request()
                    self.observability.record(
                        state.trace_id or "http-debug",
                        {
                            "event": "cg.http.error",
                            "event_id": state.event_id,
                            "error": str(exc),
                        },
                        "ERROR",
                    )
                    return web.json_response(
                        {
                            "ok": False,
                            "error": str(exc),
                            "trace_id": state.trace_id,
                            "session_id": state.session_id,
                            "messages": list(state.messages),
                            "event_id": state.event_id,
                        },
                        status=500,
                    )
                finally:
                    reset_http_debug_request(token)

            _ = app.router.add_post(self.settings.route, _handle_send)
            
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, host=self.settings.host, port=self.settings.port)
            await site.start()

            self.observability.record(
                "http-debug",
                {
                    "event": "cg.http.started",
                    "host": self.settings.host,
                    "port": self.settings.port,
                    "route": self.settings.route,
                },
                "INFO",
            )

            try:
                _ = await asyncio.Event().wait()
            finally:
                with contextlib.suppress(Exception):
                    await runner.cleanup()

        asyncio.run(_serve())

    @override
    def send(self, reply: ReplyText | FeishuReplyCard, event: UniversalEvent, trace_id: str) -> bool:
        """同步发送回复消息。目前仅支持文本回复。"""
        if isinstance(reply, ReplyText):
            # 由于 HttpDebugSender.send_text_reply 是异步的，这里需要运行它
            # 但实际上它只是操作 ContextVar，并没有真正的 I/O
            return asyncio.run(self.sender.send_text_reply(reply, event, trace_id))
        
        self.observability.record(trace_id, f"HTTP Debug channel unsupported reply type: {type(reply)}", "ERROR")
        return False

    @override
    async def download_image(self, file_id: str, event: UniversalEvent, trace_id: str) -> str:
        """本地 HTTP 调试渠道不支持图片下载。"""
        raise NotImplementedError("HTTP 调试渠道不支持图片下载")
