from typing import Annotated, Callable, TypeVar

from pydantic import Field

from src.domain.doc_decorators import qfaos_doc
from src.domain.translators.schema_translator import SchemaTranslator

F = TypeVar("F", bound=Callable[..., object])


@qfaos_doc.decorator(
    id="qfaos_pytool",
    title="qfaos_pytool",
    group="修饰器与注册入口",
    order=20,
    summary="把一个函数标记为可注册的 QFAOS 工具能力。",
    root_export=True,
    root_export_name="qfaos_pytool",
)
def qfaos_pytool(
    id: Annotated[str, Field(min_length=1, description="工具能力的唯一标识符")],
    domain: Annotated[str, Field(description="能力所属域，默认值为 tool")] = "tool",
) -> Annotated[
    Callable[[F], F],
    Field(description="一个把目标函数标记为 QFAOS 工具能力的装饰器"),
]:
    """
    [Domain Decorator] 标记函数为一个特定能力 (Capability)。
    
    设计意图：
    解耦具体业务逻辑与编排引擎。被此装饰器标记的函数在被 `SkillHub` 扫描时,
    会自动推导出对应的 `CapabilityDescription`。
    """
    def decorator(func: F) -> F:
        desc = SchemaTranslator.func_to_capability_description(func, id, domain)
        # 将描述对象附加到函数上，供 Hub 扫描识别
        setattr(func, "__qfa_capability__", desc)
        return func
    
    return decorator
