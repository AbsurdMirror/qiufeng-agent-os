from collections.abc import Mapping
from dataclasses import dataclass

from .record.recording import LogLevel, record as internal_record
from .coloring.request_coloring import (
    RequestColoringContext,
    RequestColoringState,
    is_request_colored as internal_is_request_colored,
)
from .jsonl.storage import JSONLStorageEngine
from .cli.tailer import CLILogTailer
from .trace.id_generator import generate_trace_id


@dataclass(frozen=True)
class ObservabilityHubExports:
    """
    监控中心对外暴露的能力门面。
    
    设计意图：
    将监控层的核心功能（TraceID 生成、归一化记录、染色判定）以强类型方法的形式暴露给其他层。
    使用方法而非变量，以支持 IDE 的“跳转到定义”功能，提升开发体验。
    """
    layer: str
    status: str
    jsonl_storage: JSONLStorageEngine | None = None
    cli_logger: CLILogTailer | None = None

    def trace_id_generator(self) -> str:
        """
        生成全局唯一的追踪 ID (Trace ID)。
        
        @return: 一个具有时间排序属性且全局唯一的字符串 ID。
        """
        return generate_trace_id()

    def record(
        self,
        trace_id: str,
        event_name: str,
        data: Mapping[str, object] | str | object,
        level: LogLevel | str = LogLevel.INFO,
    ) -> None:
        """
        系统级数据打点与日志记录。
        
        不仅进行数据归一化（拍平），还会根据初始化配置自动写入持久化存储（如 JSONL 文件）。
        
        @param trace_id: 追踪 ID。
        @param event_name: 事件名称，用于区分不同的打点场景。
        @param data: 待记录的数据，支持 dict, str, dataclass, Pydantic model 等。
        @param level: 日志级别，默认为 INFO。
        """
        normalized = internal_record(trace_id, event_name, data, level)
        if self.jsonl_storage:
            self.jsonl_storage.write_record(normalized)

    def is_request_colored(
        self, context: RequestColoringContext, state: RequestColoringState | None = None
    ) -> bool:
        """
        判断当前请求是否命中染色规则。
        
        染色请求通常会被开启全量详细日志或特殊的追踪逻辑。
        
        @param context: 当前请求上下文，应包含 trace_id, session_id 等信息。
        @param state: 染色规则状态。如果为 None，则仅根据上下文中的 debug 标志判定。
        @return: 是否命中染色。
        """
        return internal_is_request_colored(context, state)
