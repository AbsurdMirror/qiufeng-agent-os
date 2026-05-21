from dataclasses import dataclass, field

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
    trace_id: str
    logic_id: str
    session_id: str
    load_context_token_count: int
    event: UniversalEvent
    memory: RuntimeMemorySnapshot = field(default_factory=RuntimeMemorySnapshot)
    state: dict[str, Serializable] = field(default_factory=dict)
    model_configs: dict[str, ModelConfig] = field(default_factory=dict)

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
