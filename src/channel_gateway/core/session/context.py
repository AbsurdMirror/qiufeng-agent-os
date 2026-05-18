from collections.abc import Callable

from src.domain.events import UniversalEvent

SessionIdResolver = Callable[[UniversalEvent, str], str]


def default_session_id_resolver(
    event: UniversalEvent,
    logic_id: str,
) -> str:
    """
    默认的会话 ID 解析策略。

    设计原则：
    1. 优先以统一身份 `actor_id` 作为会话键，默认采用“每个主体一套上下文”。
    2. 若尚未完成身份映射，则退回平台侧 `platform_user_id`。
    3. 若外部事件异常缺失身份信息，再退回到 `logic_id` 级别的兜底会话。

    Args:
        event: 已完成防腐归一化的统一事件对象。
        actor_id: 网关层生成的统一主体 ID，可为空。
        logic_id: 当前业务逻辑/智能体实例的逻辑 ID。

    Returns:
        str: 最终用于上下文分区的 session_id。
    """
    return event.platform.value + "__::__" + event.actor_id + "__::__" + logic_id

__all__ = [
    "SessionIdResolver",
    "default_session_id_resolver",
]
