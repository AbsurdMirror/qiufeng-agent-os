from __future__ import annotations

import importlib
import inspect
from dataclasses import dataclass
from types import ModuleType
from typing import cast

from src.domain.doc_metadata import DOC_MARKER_ATTR, DocMarker


DOC_MODULES: tuple[str, ...] = (
    "src.domain.decorators",
    "src.domain.doc_decorators",
    "src.qfaos",
    "src.qfaos.config",
    "src.qfaos.config.channel.http",
    "src.qfaos.config.channel.feishu",
    "src.qfaos.config.model",
    "src.qfaos.config.model.litellm",
    "src.qfaos.config.model.openai_sdk",
    "src.qfaos.config.memory.backend",
    "src.qfaos.config.observability.jsonl",
    "src.qfaos.config.tools.pytool",
    "src.qfaos.qfaos",
    "src.orchestration_engine.context.execution_context",
    "src.orchestration_engine.context.hub_execution_context",
    "src.orchestration_engine.context.runtime_context",
)


@dataclass(frozen=True)
class DiscoveredDocTarget:
    obj: object
    marker: DocMarker
    module_path: str
    qualname: str
    import_path: str


def load_doc_modules() -> tuple[ModuleType, ...]:
    modules = [importlib.import_module(module_name) for module_name in DOC_MODULES]
    return tuple(modules)


def discover_doc_targets() -> tuple[DiscoveredDocTarget, ...]:
    discovered: list[DiscoveredDocTarget] = []
    seen_import_paths: set[str] = set()
    seen_ids: set[str] = set()
    for module in load_doc_modules():
        discovered.extend(_discover_from_module(module, seen_import_paths, seen_ids))
    discovered.sort(key=lambda item: (item.marker.group, item.marker.order, item.import_path))
    return tuple(discovered)


def _discover_from_module(
    module: ModuleType,
    seen_import_paths: set[str],
    seen_ids: set[str],
) -> list[DiscoveredDocTarget]:
    targets: list[DiscoveredDocTarget] = []
    members = cast(list[tuple[str, object]], inspect.getmembers(module))
    for name, member in members:
        if inspect.ismodule(member):
            continue
        targets.extend(
            _collect_target(member, module.__name__, name, seen_import_paths, seen_ids)
        )
    return targets


def _collect_target(
    member: object,
    module_path: str,
    public_name: str,
    seen_import_paths: set[str],
    seen_ids: set[str],
) -> list[DiscoveredDocTarget]:
    targets: list[DiscoveredDocTarget] = []
    marker = getattr(member, DOC_MARKER_ATTR, None)
    if isinstance(marker, DocMarker):
        member_module = getattr(member, "__module__", module_path)
        if marker.import_path_override is None and member_module != module_path:
            return targets
        import_path = marker.import_path_override or f"{module_path}.{public_name}"
        if import_path not in seen_import_paths and marker.id not in seen_ids:
            seen_import_paths.add(import_path)
            seen_ids.add(marker.id)
            qualname = getattr(member, "__qualname__", public_name)
            targets.append(
                DiscoveredDocTarget(
                    obj=member,
                    marker=marker,
                    module_path=module_path,
                    qualname=qualname,
                    import_path=import_path,
                )
            )

    if inspect.isclass(member):
        sub_members = cast(list[tuple[str, object]], inspect.getmembers(member))
        for sub_name, sub_member in sub_members:
            if sub_name.startswith("_"):
                continue
            sub_marker = getattr(sub_member, DOC_MARKER_ATTR, None)
            if not isinstance(sub_marker, DocMarker):
                continue
            import_path = (
                sub_marker.import_path_override
                or f"{module_path}.{member.__qualname__}.{sub_name}"
            )
            if import_path in seen_import_paths or sub_marker.id in seen_ids:
                continue
            seen_import_paths.add(import_path)
            seen_ids.add(sub_marker.id)
            qualname = getattr(
                sub_member,
                "__qualname__",
                f"{member.__qualname__}.{sub_name}",
            )
            targets.append(
                DiscoveredDocTarget(
                    obj=sub_member,
                    marker=sub_marker,
                    module_path=module_path,
                    qualname=qualname,
                    import_path=import_path,
                )
            )
    return targets
