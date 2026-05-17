from typing import Annotated
from pydantic import BaseModel, Field

class Jsonl(BaseModel):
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
