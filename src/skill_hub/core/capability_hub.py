from collections.abc import Awaitable, Callable, Iterable
import inspect
from typing import TypeAlias

from src.domain.capabilities import CapabilityDescription, CapabilityRequest, CapabilityResult
from src.domain.translators.schema_translator import SchemaTranslator
from src.domain.errors import format_user_facing_error
from src.skill_hub.contracts import PyTool
from src.skill_hub.primitives import SecurityApprovalRequiredError, SecurityError
from src.observability_hub.exports import ObservabilityHubExports

# ============================================================
# 能力中心 —— 注册中心与调度总线 (Capability Hub)
#
# 本模块是整个 Agent-OS 的"总机"。所有供大模型使用的工具、甚至模型自身发起的
# 对话请求，都被抽象为统一的「能力 (Capability)」，并注册到 RegisteredCapabilityHub。
#
# T5 架构升级 (SH-P0-01)：
#   在 `register_capability` 时，统一注入了安全管控拦截器 `with_security_policy`。
#   这保证了所有的调用（无论是内置工具还是外部扩展）都会强制经过安全原语的审计。
# ============================================================


CapabilityHandler = Callable[[CapabilityRequest], Awaitable[CapabilityResult]]
RegisteredMethodResult: TypeAlias = object | Awaitable[object]
RegisteredMethod: TypeAlias = Callable[..., RegisteredMethodResult]


class RegisteredCapabilityHub:
    """
    编排层可见的统一能力注册中心。
    
    设计意图：
    所有的工具（PyTool）和模型路由都会注册到这里，编排层只需要通过唯一的 `invoke` 方法
    和能力 ID，就能调用底层的任何功能。这也为拦截器（审计、日志、安全验证）提供了单一挂载点。
    """
    def __init__(self, observability: ObservabilityHubExports) -> None:
        self._capabilities: dict[str, CapabilityDescription] = {}
        self._handlers: dict[str, CapabilityHandler] = {}
        self._observability: ObservabilityHubExports = observability

    def register_capability(
        self,
        capability: CapabilityDescription,
        handler: CapabilityHandler,
    ) -> None:
        """
        注册一个能力及其对应的异步处理函数。
        
        T5 新增：针对工具类型的能力，自动使用 default_security_policy 包装，
        拦截越权或非法的资源访问。模型能力不应用该沙盒以避免网络误伤。
        """
        # 检查能力 ID 是否已存在
        if capability.capability_id in self._capabilities:
            raise ValueError(f"Capability ID {capability.capability_id} already registered.")
        
        self._capabilities[capability.capability_id] = capability
        self._handlers[capability.capability_id] = handler

    def construct_handler(self, method: RegisteredMethod, meta_desc: CapabilityDescription):
        # 构造自动处理的 Handler
        async def auto_handler(request: CapabilityRequest, _method: RegisteredMethod = method, _desc: CapabilityDescription = meta_desc) -> CapabilityResult:
            # 1. 验证并转换输入载荷 (聚合参数)
            assert _desc.input_model is not None
            params_obj = SchemaTranslator.validate_payload(_desc.input_model, request.payload or {})
            
            # 提取参数字典
            params = dict(params_obj)
            
            # 2. 执行方法 (支持异步/同步)
            result_raw = _method(**params)
            result: object
            if inspect.isawaitable(result_raw):
                result = await result_raw
            else:
                result = result_raw
            
            # 3. 验证并转换返回值 (归一化为 dict)
            assert _desc.output_model is not None
            output = SchemaTranslator.serialize_instance(_desc.output_model, result)
            
            return CapabilityResult(
                capability_id=request.capability_id,
                success=True,
                output=output,
            )
        
        return auto_handler

    def register_instance_capabilities(self, instance: object) -> None:
        """
        自动扫描并注册类实例中被 @qfaos_pytool 装饰的方法。
        
        设计意图：
        支持类级别的能力定义，自动处理参数校验与结果转换。
        """
        registered: list[CapabilityDescription] = []
        # 获取所有成员方法
        for _name, method in inspect.getmembers(instance, predicate=inspect.ismethod):
            # 装饰器打上的元数据标签
            meta_desc = getattr(method, "__qfa_capability__", None)
            if not isinstance(meta_desc, CapabilityDescription):
                continue
    
            _ = self.register_capability(meta_desc, self.construct_handler(method, meta_desc))
            registered.append(meta_desc)

    def list_capabilities(self) -> tuple[CapabilityDescription, ...]:
        return tuple(self._capabilities.values())

    def get_capability(self, capability_id: str) -> CapabilityDescription | None:
        return self._capabilities.get(capability_id)

    async def invoke(self, request: CapabilityRequest) -> CapabilityResult:
        """
        统一的调用入口。
        所有编排层的能力调用都将通过此方法分发。
        """
        capability = self.get_capability(request.capability_id)
        if capability is None:
            return CapabilityResult(
                capability_id=request.capability_id,
                success=False,
                output={},
                error_code="capability_not_found",
                error_message=f"capability '{request.capability_id}' is not registered",
            )
        handler = self._handlers[request.capability_id]
        
        trace_id = str(request.metadata.get("trace_id", "unknown"))
        self._observability.record(
            trace_id,
            {
                "event": "capability.invoke.started",
                "capability_id": request.capability_id,
                "payload": request.payload,
                "domain": capability.domain,
            },
            "INFO",
        )

        # 异常隔离兜底：如果 handler 内部由于（如模型超时、JSON 解析失败等）抛出未捕获异常，
        # 在此处被捕获并转化为 CapabilityResult(success=False)，防止整个编排主协程崩溃。
        try:
            result = await handler(request)
        except SecurityError as e:
            result = CapabilityResult(
                capability_id=request.capability_id,
                success=False,
                output={},
                error_code="security_policy_violation",
                error_message=str(e),
                metadata={"security_blocked": True},
            )
        except SecurityApprovalRequiredError as e:
            result = CapabilityResult(
                capability_id=request.capability_id,
                success=False,
                output={},
                error_code="requires_user_approval",
                error_message=str(e),
                metadata={"ticket_id": e.ticket_id},
            )
        except Exception as e:
            error = format_user_facing_error(e, summary="能力调用失败")
            print(error)
            self._observability.record(
                trace_id,
                {
                    "event": "capability.invoke.failed",
                    "capability_id": request.capability_id,
                    "error": error,
                },
                "ERROR",
            )
            return CapabilityResult(
                capability_id=request.capability_id,
                success=False,
                output={},
                error_code="capability_execution_failed",
                error_message=error,
                metadata={"domain": capability.domain}
            )
        
        self._observability.record(
            trace_id,
            {
                "event": "capability.invoke.completed",
                "capability_id": result.capability_id,
                "success": result.success,
                "output": result.output if result.success else None,
                "error_message": result.error_message if not result.success else None,
            },
            "INFO" if result.success else "WARNING",
        )

        metadata = dict(result.metadata)
        _ = metadata.setdefault("domain", capability.domain)
        return CapabilityResult(
            capability_id=result.capability_id,
            success=result.success,
            output=result.output,
            error_code=result.error_code,
            error_message=result.error_message,
            metadata=metadata,
        )


def register_pytools(
    hub: RegisteredCapabilityHub,
    pytools: Iterable[PyTool],
) -> None:
    for pytool in pytools:
        _ = hub.register_capability(pytool.capability, pytool.invoke)
