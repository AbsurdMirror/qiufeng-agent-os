from enum import Enum
from typing import Annotated
from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc

class Backend(str, Enum):
    """记忆后端类型枚举"""
    InMemory = "in_memory"
    Redis = "redis"
    Jsonl = "jsonl"

@qfaos_doc.config(
    id="Config.memory.Memory",
    title="Config.memory.Memory",
    group="配置类",
    order=60,
    summary="记忆模块配置。",
)
class Memory(BaseModel):
    """记忆模块配置。

    说明：
    - `load_context_token_count` 控制 RuntimeContext 初始化时最多加载多少历史 token。
    - 该值不是单次模型窗口，而是“运行时上下文工作集上限”。
    """

    backend: Annotated[
        Backend,
        Field(description="记忆后端：in_memory, redis 或 jsonl"),
    ]
    redis_url: Annotated[
        str | None,
        Field(
            default=None,
            description="Redis 连接地址；当 backend 为 redis 且此项为空时，回退到环境变量 REDIS_URL 或默认值",
        ),
    ] = None
    jsonl_storage_dir: Annotated[
        str,
        Field(
            default=".storage",
            description="JSONL 存储目录；当 backend 为 jsonl 或自动降级到 jsonl 时使用",
        ),
    ] = ".storage"
    cold_memory_path: Annotated[
        str,
        Field(
            default=".storage/cold_memory.db",
            description="冷记忆（SQLite）存储路径",
        ),
    ] = ".storage/cold_memory.db"
    load_context_token_count: Annotated[
        int,
        Field(
            default=1_000_000,
            ge=1,
            description="初始化 RuntimeContext 时允许加载的最大历史 token 数，默认 1000000",
        ),
    ] = 1_000_000
