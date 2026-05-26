from dataclasses import dataclass, field
from typing import Annotated

from pydantic import Field
from src.domain.doc_decorators import qfaos_doc
from src.domain.context import RuntimeMemorySnapshot
from src.domain.events import UniversalEvent
from src.domain.types import Serializable
from src.qfaos.config.model import ModelConfig


@qfaos_doc.cls(
    id="RuntimeContext",
    title="RuntimeContext",
    group="执行上下文",
    order=40,
    summary="编排引擎执行时的运行时上下文数据容器。",
)
@dataclass
class RuntimeContext:
    """
    编排引擎执行时的运行时上下文 (Runtime Context)。
    
    设计意图：
    贯穿 Agent 单次执行生命周期的状态容器，承载了追踪信息、业务标识以及运行期动态数据。
    该类仅持有持久化相关的纯数据对象。
    
    Attributes:
        trace_id (str): 全链路追踪 ID。
        logic_id (str): 业务逻辑 ID (Agent ID)。
        session_id (str): 会话 ID。
        event (UniversalEvent): 触发本次执行的原始事件。
        memory (RuntimeMemorySnapshot): 历史记忆数据的只读视图快照。
        state (dict[str, Serializable]): 动态状态变量容器。
    """
    trace_id: Annotated[str, Field(description="本次执行请求的全链路追踪 ID。")]
    logic_id: Annotated[str, Field(description="当前命中的业务逻辑或执行节点标识。")]
    session_id: Annotated[str, Field(description="当前逻辑下的会话分区键。")]
    load_context_token_count: Annotated[int, Field(description="初始化上下文时已加载历史内容的估算 token 数。")]
    event: Annotated[UniversalEvent, Field(description="触发本次执行的原始统一事件对象。")]
    memory: Annotated[
        RuntimeMemorySnapshot,
        Field(description="当前会话已加载的记忆快照，包含历史块、增量块与系统提示。"),
    ] = field(default_factory=RuntimeMemorySnapshot)
    state: Annotated[
        dict[str, Serializable],
        Field(description="当前执行链路可读写的运行态状态字典。"),
    ] = field(default_factory=dict)
    model_configs: Annotated[
        dict[str, ModelConfig],
        Field(description="当前会话覆盖后的按模型名索引的运行时模型配置。"),
    ] = field(default_factory=dict)

    def get_state(self, key: str, default: Serializable | None = None) -> Serializable | None:
        """安全地从当前上下文中读取状态变量"""
        return self.state.get(key, default)

    def set_state(self, key: str, value: Serializable) -> None:
        """更新当前上下文中的状态变量"""
        self.state[key] = value

    def snapshot(self) -> dict[str, object]:
        """
        生成当前上下文的深拷贝快照。
        用于在持久化或快照回滚时，防止引用类型被意外篡改。
        """
        return {
            "trace_id": self.trace_id,
            "logic_id": self.logic_id,
            "session_id": self.session_id,
            "load_context_token_count": self.load_context_token_count,
            "memory": self.memory,
            "state": dict(self.state),
        }
