import inspect
from contextvars import ContextVar, Token
from collections.abc import Callable, Awaitable, Sequence
from enum import Enum
from typing import cast

from .core import (
    PolicyResult,
    create_async_secure_action,
    create_sync_secure_action,
)

# --- 内置原语枚举 ---

class BuiltinPrimitive(Enum):
    """内置安全原语枚举。"""
    FILESYSTEM = "filesystem"
    SHELL = "shell"

def build_secure_primitive(
    action: Callable[..., object],
    policy: Callable[..., PolicyResult | Awaitable[PolicyResult]],
) -> Callable[..., object]:
    """
    构建一个受安全策略保护的原语执行函数。
    支持同步/异步的自动适配。
    """
    # 决定使用哪个工厂
    if inspect.iscoroutinefunction(action) or inspect.iscoroutinefunction(policy):
        secure_action = create_async_secure_action(
            cast(Callable[..., object | Awaitable[object]], action), 
            policy
        )
    else:
        secure_action = create_sync_secure_action(
            action, 
            cast(Callable[..., PolicyResult], policy)
        )

    return secure_action

class SecurityPrimitiveManager:
    """
    安全原语管理器。
    
    集成了注册中心、内置原语启用以及动态调用门面（支持票据上下文自动注入）。
    """
    _primitives: dict[str, Callable[..., object]]
    _approved_ticket_id_ctx: ContextVar[str | None]

    def __init__(self, context_name: str = "qfaos_approved_ticket_id") -> None:
        """
        初始化管理器。
        
        Args:
            context_name: ContextVar 的唯一名称，用于实例间的上下文隔离。
        """
        self._primitives = {}
        self._approved_ticket_id_ctx = ContextVar(context_name, default=None)

    def set_approved_ticket_id(self, ticket_id: str | None) -> Token[str | None]:
        """为当前调用链临时注入审批票据。"""
        return self._approved_ticket_id_ctx.set(ticket_id)

    def reset_approved_ticket_id(self, token: Token[str | None]) -> None:
        """恢复票据上下文。"""
        self._approved_ticket_id_ctx.reset(token)

    def register_primitive(self, name: str, primitive: Callable[..., object]) -> None:
        """注册一个安全原语。"""
        self._primitives[name] = primitive

    def register(self, name: str, action: Callable[..., object], policy: Callable[..., PolicyResult | Awaitable[PolicyResult]]) -> None:
        """注册一个安全原语。"""
        self._primitives[name] = build_secure_primitive(action, policy)

    def enable_builtins(
        self, 
        builtins: list[BuiltinPrimitive], 
        working_dir: str | None = None,
        **kwargs: object
    ) -> None:
        """根据枚举数组启用内置安全原语。"""
        from .builtins.fs import SecureFileSystem
        from .builtins.shell import SecureShell
        
        for bp in builtins:
            if bp == BuiltinPrimitive.FILESYSTEM:
                fs = SecureFileSystem(
                    working_dir=working_dir or ".",
                    blacklist_patterns=cast(Sequence[str] | None, kwargs.get("fs_blacklist")),
                    whitelist_patterns=cast(Sequence[str] | None, kwargs.get("fs_whitelist"))
                )
                self.register_primitive("read_text", fs.read_text)
                self.register_primitive("write_text", fs.write_text)
            elif bp == BuiltinPrimitive.SHELL:
                shell = SecureShell(
                    working_dir=working_dir or ".",
                    blacklist_cmds=cast(Sequence[str] | None, kwargs.get("shell_blacklist")),
                    whitelist_cmds=cast(Sequence[str] | None, kwargs.get("shell_whitelist"))
                )
                self.register_primitive("execute", shell.execute)

    def __getattr__(self, name: str) -> Callable[..., object]:
        """
        动态获取并调用原语，支持自动注入 ContextVar 中的 ticket_id。
        """
        primitive = self._primitives.get(name)
        if primitive is None:
            raise AttributeError(f"Security primitive '{name}' not found in this manager.")

        def _wrapped(*args: object, **kwargs: object) -> object:
            # 自动从实例维护的上下文变量中获取票据
            approved_ticket_id = self._approved_ticket_id_ctx.get()
            if approved_ticket_id and "approved_ticket_id" not in kwargs:
                # 浅拷贝 kwargs 避免修改原始输入
                new_kwargs = dict(kwargs)
                new_kwargs["approved_ticket_id"] = approved_ticket_id
                return primitive(*args, **new_kwargs)
            return primitive(*args, **kwargs)

        return _wrapped
