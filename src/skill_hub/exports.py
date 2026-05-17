from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from src.domain.capabilities import CapabilityDescription, CapabilityRequest, CapabilityResult
from .core.capability_hub import RegisteredCapabilityHub
from .primitives.registry import SecurityPrimitiveManager


@dataclass(frozen=True)
class SkillHubExports:
    layer: str
    status: str

    capability_hub: RegisteredCapabilityHub
    primitive_manager: SecurityPrimitiveManager

    list_capabilities: Callable[[], tuple[CapabilityDescription, ...]]
    get_capability: Callable[[str], CapabilityDescription | None]
    invoke_capability: Callable[[CapabilityRequest], Awaitable[CapabilityResult]]
