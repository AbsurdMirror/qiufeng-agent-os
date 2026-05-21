from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DocItemKind(str, Enum):
    CLASS = "class"
    METHOD = "method"
    FUNCTION = "function"
    CONFIG_MODEL = "config_model"
    DECORATOR_API = "decorator_api"
    NAMESPACE = "namespace"


@dataclass(frozen=True)
class DocExportTarget:
    include_in_markdown: bool = True
    include_in_json: bool = True
    include_in_root_init: bool = False


@dataclass(frozen=True)
class DocMarker:
    id: str
    kind: DocItemKind
    title: str
    group: str
    order: int = 0
    summary: str = ""
    root_export: bool = False
    root_export_name: str | None = None
    import_path_override: str | None = None
    examples: tuple[str, ...] = field(default_factory=tuple)
    export_target: DocExportTarget = field(default_factory=DocExportTarget)


@dataclass(frozen=True)
class DocField:
    name: str
    type_repr: str
    description: str
    required: bool
    default_repr: str | None = None


@dataclass(frozen=True)
class DocCallable:
    signature: str
    parameters: tuple[DocField, ...] = field(default_factory=tuple)
    return_type_repr: str | None = None
    return_description: str | None = None
    input_schema: dict[str, object] = field(default_factory=dict)
    output_schema: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DocItem:
    id: str
    kind: DocItemKind
    title: str
    summary: str
    group: str
    order: int
    module_path: str
    qualname: str
    import_path: str
    docstring: str
    callable_info: DocCallable | None = None
    fields: tuple[DocField, ...] = field(default_factory=tuple)
    methods: tuple["DocItem", ...] = field(default_factory=tuple)
    examples: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, str | int | bool] = field(default_factory=dict)
    root_export_name: str | None = None


DOC_MARKER_ATTR = "__qfa_doc__"
