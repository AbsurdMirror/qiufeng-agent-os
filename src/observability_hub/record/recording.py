from typing import cast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, is_dataclass, asdict
from enum import Enum
import time

from pydantic import BaseModel as PydanticBaseModel
from src.domain.errors import format_user_facing_error
from src.domain.types import Serializable


class LogLevel(str, Enum):
    """日志级别枚举，遵循标准 Syslog 规范"""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass(frozen=True)
class NormalizedRecord:
    """
    归一化后的监控记录实体。
    所有进入监控中心的异构数据（如字符串、嵌套字典、Pydantic模型），
    最终都会被拍平并转换为此结构，以便于后续持久化到 JSONL 或 Elasticsearch。
    """
    trace_id: str
    event_name: str
    level: LogLevel
    payload: Serializable
    timestamp_ms: int


def record(
    trace_id: str,
    event_name: str,
    data: object,
    level: LogLevel | str = LogLevel.INFO,
) -> NormalizedRecord:
    """
    系统级数据打点与日志记录的统一入口。
    
    Args:
        trace_id: 必须携带的追踪ID，用于串联单次请求的所有日志
        event_name: 事件名称，用于区分不同的打点场景
        data: 任意格式的原始数据（支持字符串、嵌套字典、BaseModel实例）
        level: 日志级别
        
    Returns:
        NormalizedRecord: 归一化后的记录实体
    """
    if not isinstance(level, LogLevel):
        try:
            level = LogLevel(str(level).upper())
        except Exception as exc:
            raise ValueError(format_user_facing_error(exc, summary=f"日志级别 {level} 无效，必须为 {LogLevel.__members__.keys()} 中的一个"))
    payload = _normalize_data(data)
    return NormalizedRecord(
        trace_id=trace_id,
        event_name=event_name,
        level=level,
        payload=payload,
        timestamp_ms=int(time.time() * 1000),
    )

def _normalize_data(data: object, memo: set[int] | None = None) -> Serializable:
    if memo is None:
        memo = set()

    # 1. 基础标量类型：直接终止递归
    if data is None or isinstance(data, (str, bytes, int, float, bool)):
        return f"{data}"

    # 2. 循环引用检测：使用对象 ID
    # 注意：只有可变对象或复杂对象才需要记录 ID，这里简单起见记录所有非标量
    obj_id = id(data)
    if obj_id in memo:
        return f"<Circular Reference @{obj_id}>"
    memo.add(obj_id)

    # 3. 处理 Mapping (dict 等)
    if isinstance(data, Mapping):
        data_mapping = cast(Mapping[object, object], data)
        # 遍历data的key，必须是str
        res_map: dict[str, Serializable] = {}
        for key, value in data_mapping.items():
            if not isinstance(key, str):
                raise ValueError(f"字典键必须是字符串类型，得到: {type(key)}")
            res_map[key] = _normalize_data(value, memo)
        return res_map

    # 4. 处理 Pydantic BaseModel
    if isinstance(data, PydanticBaseModel):
        # 递归处理 dump 后的结果
        return _normalize_data(data.model_dump(), memo)

    # 5. 处理 dataclass
    if is_dataclass(data) and not isinstance(data, type):
        # 递归处理 asdict 后的结果
        return _normalize_data(asdict(data), memo)

    # 6. 处理 Sequence (list, tuple 等)
    # 显式排除 str 和 bytes，它们已在步骤 1 处理为标量
    if isinstance(data, Sequence):
        res: list[Serializable] = []
        for item in data:
            res.append(_normalize_data(item, memo))
        return res

    # 7. 兜底逻辑
    return f"{data}"
