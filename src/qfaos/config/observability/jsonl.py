from typing import Annotated
from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc

@qfaos_doc.config(
    id="Config.observability.Jsonl",
    title="Config.observability.Jsonl",
    group="配置类",
    order=70,
    summary="JSONL 日志观测配置。",
)
class Jsonl(BaseModel):
    """JSONL 格式日志观测配置模型。"""
    log_dir: Annotated[
        str,
        Field(default="logs", description="JSONL 日志目录"),
    ] = "logs"
    max_bytes: Annotated[
        int,
        Field(default=10 * 1024 * 1024, ge=1, description="单个 JSONL 文件最大字节数"),
    ] = 10 * 1024 * 1024
    backup_count: Annotated[
        int,
        Field(default=5, ge=1, description="JSONL 轮转备份数量"),
    ] = 5
