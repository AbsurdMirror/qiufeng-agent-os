from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from src.domain.doc_decorators import qfaos_doc

@qfaos_doc.config(
    id="Config.channel.HTTP",
    title="Config.channel.HTTP",
    group="配置类",
    order=20,
    summary="本地 HTTP 调试渠道配置。",
)
class HTTP(BaseModel):
    """本地 HTTP 调试渠道配置。"""

    host: Annotated[
        str,
        Field(default="127.0.0.1", description="本地 HTTP 调试服务监听地址"),
    ] = "127.0.0.1"
    port: Annotated[
        int,
        Field(default=18080, ge=1, le=65535, description="本地 HTTP 调试服务监听端口"),
    ] = 18080
    route: Annotated[
        str,
        Field(default="/send", description="本地调试消息发送路由"),
    ] = "/send"
    default_user_id: Annotated[
        str,
        Field(default="local-debug-user", min_length=1, description="默认调试用户 ID"),
    ] = "local-debug-user"
    request_timeout_seconds: Annotated[
        float,
        Field(default=60.0, gt=0, description="单次 HTTP 调试请求超时时间（秒）"),
    ] = 60.0

    @field_validator("route")
    @classmethod
    def _normalize_route(cls, value: str) -> str:
        route = value.strip()
        if not route:
            raise ValueError("route 不能为空")
        if not route.startswith("/"):
            route = f"/{route}"
        if len(route) > 1:
            route = route.rstrip("/")
        return route
