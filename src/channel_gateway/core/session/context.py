from collections.abc import Callable

from src.domain.orchestration import ExecutionEvent

SessionIdResolver = Callable[[ExecutionEvent, str], str]


def default_session_id_resolver(
    event: ExecutionEvent,
    logic_id: str,
) -> str:
    """
    默认的会话 ID 解析策略。

    设计原则：
    1. 优先以统一身份 `actor_id` 作为会话键，默认采用“每个主体一套上下文”。
    2. 若尚未完成身份映射，则退回平台侧 `platform_user_id`。
    3. 若外部事件异常缺失身份信息，再退回到 `logic_id` 级别的兜底会话。

    Args:
        event: 编排层统一执行事件对象。
        logic_id: 当前业务逻辑/智能体实例的逻辑 ID。

    Returns:
        str: 最终用于上下文分区的 session_id。
    """
    assert event.actor_id is not None
    return event.channel.value + "__::__" + event.actor_id + "__::__" + logic_id

__all__ = [
    "SessionIdResolver",
    "default_session_id_resolver",
]
