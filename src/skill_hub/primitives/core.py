import functools
import inspect
import time
import uuid
from collections.abc import Callable, Awaitable
from enum import Enum
from typing import cast, TypeAlias, TypeVar, Protocol

# ============================================================
# 安全原语核心定义
# ============================================================

class SecurityError(Exception):
    """黑名单拦截抛出的异常。"""
    pass

class SecurityApprovalRequiredError(Exception):
    """灰名单拦截抛出的异常，包含生成的 ticket_id。"""
    def __init__(self, ticket_id: str, message: str):
        super().__init__(message)
        self.ticket_id: str = ticket_id

class TicketStore:
    """内存 Ticket 存储凭证系统。"""
    _tickets: dict[str, float]
    ttl_seconds: int

    def __init__(self, ttl_seconds: int = 3600):
        self._tickets = {}
        self.ttl_seconds = ttl_seconds

    def _gc(self) -> None:
        now = time.time()
        expired = [tid for tid, expiry in self._tickets.items() if now > expiry]
        for tid in expired:
            del self._tickets[tid]

    def generate(self) -> str:
        self._gc()
        ticket_id = str(uuid.uuid4())
        self._tickets[ticket_id] = time.time() + self.ttl_seconds
        return ticket_id

    def is_valid(self, ticket_id: str) -> bool:
        self._gc()
        expiry = self._tickets.get(ticket_id)
        return bool(expiry and time.time() <= expiry)

    def consume(self, ticket_id: str) -> None:
        _ = self._tickets.pop(ticket_id, None)

_global_ticket_store = TicketStore()

class PolicyDecision(Enum):
    ALLOW = "allow"             # 白名单：直接放行
    DENY = "deny"               # 黑名单：立刻抛出异常拒绝
    REQUIRE_TICKET = "require_ticket"  # 灰名单：要求用户审批

PolicyResult: TypeAlias = PolicyDecision | tuple[PolicyDecision, str | None]

def _normalize_policy_result(result: PolicyResult) -> tuple[PolicyDecision, str | None]:
    if isinstance(result, tuple) and len(result) == 2:
        return result
    return result, None

T = TypeVar("T", covariant=True)

class SyncSecureAction(Protocol[T]):
    """同步安全动作协议"""
    def __call__(self, *args: object, approved_ticket_id: str | None = None, **kwargs: object) -> T: ...

class AsyncSecureAction(Protocol[T]):
    """异步安全动作协议"""
    def __call__(self, *args: object, approved_ticket_id: str | None = None, **kwargs: object) -> Awaitable[T]: ...

def create_async_secure_action(
    action_func: Callable[..., T | Awaitable[T]],
    policy_func: Callable[..., PolicyResult | Awaitable[PolicyResult]],
    *,
    ticket_store: TicketStore = _global_ticket_store,
) -> AsyncSecureAction[T]:
    """创建异步安全原语包装器。"""
    action_sig = inspect.signature(action_func)

    @functools.wraps(action_func)
    async def async_wrapper(*args: object, approved_ticket_id: str | None = None, **kwargs: object) -> T:
        bound = action_sig.bind(*args, **kwargs)
        bound.apply_defaults()
        normalized_kwargs = bound.arguments

        decision_raw = policy_func(**normalized_kwargs)
        if inspect.isawaitable(decision_raw):
            decision_raw = await decision_raw
        
        decision, message = _normalize_policy_result(decision_raw)

        async def _execute_action() -> T:
            res = action_func(**normalized_kwargs)
            if inspect.isawaitable(res):
                return await res
            return cast(T, res)

        if decision == PolicyDecision.ALLOW:
            return await _execute_action()
        if decision == PolicyDecision.DENY:
            raise SecurityError(message or "Action denied by policy.")
        if decision == PolicyDecision.REQUIRE_TICKET:
            if approved_ticket_id and ticket_store.is_valid(approved_ticket_id):
                return await _execute_action()
            ticket_id = ticket_store.generate()
            raise SecurityApprovalRequiredError(ticket_id, message or "Action requires user approval.")
        raise SecurityError("Invalid policy decision.")

    # 注入签名
    sig_params = list(action_sig.parameters.values()) + [
        inspect.Parameter("approved_ticket_id", kind=inspect.Parameter.KEYWORD_ONLY, default=None, annotation=str | None)
    ]
    setattr(async_wrapper, "__signature__", inspect.Signature(
        parameters=sig_params, return_annotation=cast(object, action_sig.return_annotation)
    ))
    return async_wrapper

def create_sync_secure_action(
    action_func: Callable[..., T],
    policy_func: Callable[..., PolicyResult],
    *,
    ticket_store: TicketStore = _global_ticket_store,
) -> SyncSecureAction[T]:
    """创建同步安全原语包装器。"""
    if inspect.iscoroutinefunction(action_func) or inspect.iscoroutinefunction(policy_func):
        raise ValueError("Action and Policy must be synchronous for create_sync_secure_action.")

    action_sig = inspect.signature(action_func)

    @functools.wraps(action_func)
    def sync_wrapper(*args: object, approved_ticket_id: str | None = None, **kwargs: object) -> T:
        bound = action_sig.bind(*args, **kwargs)
        bound.apply_defaults()
        normalized_kwargs = bound.arguments

        decision_raw = policy_func(**normalized_kwargs)
        decision, message = _normalize_policy_result(decision_raw)

        if decision == PolicyDecision.ALLOW:
            return action_func(**normalized_kwargs)
        if decision == PolicyDecision.DENY:
            raise SecurityError(message or "Action denied by policy.")
        if decision == PolicyDecision.REQUIRE_TICKET:
            if approved_ticket_id and ticket_store.is_valid(approved_ticket_id):
                return action_func(**normalized_kwargs)
            ticket_id = ticket_store.generate()
            raise SecurityApprovalRequiredError(ticket_id, message or "Action requires user approval.")
        raise SecurityError("Invalid policy decision.")

    sig_params = list(action_sig.parameters.values()) + [
        inspect.Parameter("approved_ticket_id", kind=inspect.Parameter.KEYWORD_ONLY, default=None, annotation=str | None)
    ]
    setattr(sync_wrapper, "__signature__", inspect.Signature(
        parameters=sig_params, return_annotation=cast(object, action_sig.return_annotation)
    ))
    return sync_wrapper
