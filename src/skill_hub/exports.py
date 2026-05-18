from dataclasses import dataclass

from src.domain.capabilities import CapabilityDescription, CapabilityRequest, CapabilityResult
from .core.capability_hub import RegisteredCapabilityHub
from .primitives.registry import SecurityPrimitiveManager


@dataclass(frozen=True)
class SkillHubExports:
    """
    技能与工具层的强类型模块导出容器。
    
    设计意图：
    将技能层的核心功能（能力查询、工具调用）以强类型方法的形式暴露给其他层。
    使用方法而非变量，以支持 IDE 的“跳转到定义”功能，提升开发体验。
    """
    layer: str
    status: str

    capability_hub: RegisteredCapabilityHub
    primitive_manager: SecurityPrimitiveManager

    def list_capabilities(self) -> tuple[CapabilityDescription, ...]:
        """
        列出当前注册的所有能力描述。
        
        @return: 能力描述的元组。
        """
        return self.capability_hub.list_capabilities()

    def get_capability(self, capability_id: str) -> CapabilityDescription | None:
        """
        根据 ID 获取指定的能力描述。
        
        @param capability_id: 能力的唯一标识符。
        @return: 能力描述对象，若不存在则返回 None。
        """
        return self.capability_hub.get_capability(capability_id)

    async def invoke_capability(self, request: CapabilityRequest) -> CapabilityResult:
        """
        异步调用指定的能力（工具）。
        
        @param request: 调用请求参数。
        @return: 调用结果。
        """
        return await self.capability_hub.invoke(request)
