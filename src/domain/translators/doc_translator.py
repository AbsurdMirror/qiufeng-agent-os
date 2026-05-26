from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import MISSING, is_dataclass
from typing import Annotated, cast, get_args, get_origin, get_type_hints

from pydantic import BaseModel
from pydantic.fields import FieldInfo

from src.domain.capabilities import CapabilityDescription
from src.domain.doc_metadata import DocCallable, DocField, DocItem, DocItemKind, DocMarker
from src.domain.doc_registry import DiscoveredDocTarget
from src.domain.translators.schema_translator import SchemaTranslator


class DocTranslator:
    @staticmethod
    def target_to_doc_item(target: DiscoveredDocTarget) -> DocItem:
        marker = target.marker
        obj = target.obj
        if marker.kind == DocItemKind.NAMESPACE:
            return DocItem(
                id=marker.id,
                kind=marker.kind,
                title=marker.title,
                summary=_resolve_summary(marker, obj, target.import_path),
                group=marker.group,
                order=marker.order,
                module_path=target.module_path,
                qualname=target.qualname,
                import_path=target.import_path,
                docstring=_resolve_docstring(obj, target.import_path),
                examples=marker.examples,
                metadata={"root_export": marker.root_export},
                root_export_name=marker.root_export_name,
            )
        if inspect.isclass(obj):
            return DocTranslator.class_to_doc_item(target)
        if callable(obj):
            return DocTranslator.function_to_doc_item(target)
        raise TypeError(f"Unsupported doc target: {target.import_path}")

    @staticmethod
    def function_to_doc_item(target: DiscoveredDocTarget) -> DocItem:
        obj = target.obj
        assert callable(obj)
        marker = target.marker
        callable_info = _build_callable_info(obj, marker)
        return DocItem(
            id=marker.id,
            kind=marker.kind,
            title=marker.title,
            summary=_resolve_summary(marker, obj, target.import_path),
            group=marker.group,
            order=marker.order,
            module_path=target.module_path,
            qualname=target.qualname,
            import_path=target.import_path,
            docstring=_resolve_docstring(obj, target.import_path),
            callable_info=callable_info,
            examples=marker.examples,
            metadata={"root_export": marker.root_export},
            root_export_name=marker.root_export_name,
        )

    @staticmethod
    def class_to_doc_item(target: DiscoveredDocTarget) -> DocItem:
        obj = target.obj
        assert inspect.isclass(obj)
        marker = target.marker
        callable_info: DocCallable | None = None
        if obj.__init__ is not object.__init__:
            callable_info = _build_callable_info(obj.__init__, marker)
        if issubclass(obj, BaseModel):
            fields = _build_model_fields(obj)
        elif is_dataclass(obj):
            fields = _build_dataclass_fields(obj)
        else:
            fields = ()
        methods: list[DocItem] = []
        members = cast(list[tuple[str, object]], inspect.getmembers(obj))
        for _, member in members:
            sub_marker = getattr(member, "__qfa_doc__", None)
            if not isinstance(sub_marker, DocMarker):
                continue
            if sub_marker.kind != DocItemKind.METHOD:
                continue
            assert callable(member)
            methods.append(
                DocTranslator.function_to_doc_item(
                    DiscoveredDocTarget(
                        obj=member,
                        marker=sub_marker,
                        module_path=target.module_path,
                        qualname=getattr(member, "__qualname__", obj.__qualname__),
                        import_path=(
                            sub_marker.import_path_override
                            or f"{target.module_path}.{obj.__qualname__}.{member.__name__}"
                        ),
                    )
                )
            )
        methods.sort(key=lambda item: (item.order, item.import_path))
        return DocItem(
            id=marker.id,
            kind=marker.kind,
            title=marker.title,
            summary=_resolve_summary(marker, obj, target.import_path),
            group=marker.group,
            order=marker.order,
            module_path=target.module_path,
            qualname=target.qualname,
            import_path=target.import_path,
            docstring=_resolve_docstring(obj, target.import_path),
            callable_info=callable_info,
            fields=fields,
            methods=tuple(methods),
            examples=marker.examples,
            metadata={"root_export": marker.root_export},
            root_export_name=marker.root_export_name,
        )


def _build_callable_info(func: Callable[..., object], marker: DocMarker) -> DocCallable:
    signature = inspect.signature(func)
    hints = cast(dict[str, object], get_type_hints(func, include_extras=True))
    parameters: list[DocField] = []
    input_schema: dict[str, object] = {}
    output_schema: dict[str, object] = {}

    capability = getattr(func, "__qfa_capability__", None)
    if isinstance(capability, CapabilityDescription):
        input_schema = capability.input_schema
        output_schema = capability.output_schema
    elif marker.kind in (DocItemKind.FUNCTION, DocItemKind.CONFIG_MODEL):
        try:
            input_model = SchemaTranslator.func_to_input_model(func)
            output_model = SchemaTranslator.func_to_output_model(func)
        except Exception:
            input_schema = {}
            output_schema = {}
        else:
            input_schema = SchemaTranslator.model_to_schema(
                input_model,
                is_input=True,
                func=func,
            )
            output_schema = SchemaTranslator.model_to_schema(
                output_model,
                is_input=False,
                func=func,
            )

    for name, param in signature.parameters.items():
        if name in {"self", "cls"}:
            continue
        annotation = hints.get(name, cast(object, param.annotation))
        parsed_annotation, description = _parse_description(annotation)
        default_value = cast(object, param.default)
        parameters.append(
            DocField(
                name=name,
                type_repr=_annotation_to_string(parsed_annotation),
                description=description or "",
                required=default_value is inspect.Parameter.empty,
                default_repr=(
                    None
                    if default_value is inspect.Parameter.empty
                    else repr(default_value)
                ),
            )
        )

    return_annotation = hints.get("return", cast(object, signature.return_annotation))
    parsed_return, return_description = _parse_description(return_annotation)
    return DocCallable(
        signature=str(signature),
        parameters=tuple(parameters),
        return_type_repr=(
            _annotation_to_string(parsed_return) if parsed_return is not None else None
        ),
        return_description=return_description,
        input_schema=input_schema,
        output_schema=output_schema,
    )


def _build_model_fields(model_cls: type[BaseModel]) -> tuple[DocField, ...]:
    _ = model_cls.model_rebuild()
    fields: list[DocField] = []
    for field_name, field_info in model_cls.model_fields.items():
        default_repr: str | None = None
        if field_info.default_factory is not None:
            default_repr = "<factory>"
        elif not field_info.is_required():
            default_repr = repr(cast(object, field_info.default))
        fields.append(
            DocField(
                name=field_name,
                type_repr=_annotation_to_string(cast(object, field_info.annotation)),
                description=(field_info.description or "").strip(),
                required=field_info.is_required(),
                default_repr=default_repr,
            )
        )
    return tuple(fields)


def _build_dataclass_fields(model_cls: type[object]) -> tuple[DocField, ...]:
    fields: list[DocField] = []
    raw_fields = cast(tuple[object, ...], getattr(model_cls, "__dataclass_fields__", {}).values())
    for raw_field in raw_fields:
        field_info = raw_field
        field_name = cast(str, getattr(field_info, "name"))
        field_type = cast(object, getattr(field_info, "type"))
        parsed_field_type, description = _parse_description(field_type)
        field_default = cast(object, getattr(field_info, "default"))
        field_default_factory = cast(object, getattr(field_info, "default_factory"))
        metadata_desc = ""
        metadata = cast(dict[str, object], getattr(field_info, "metadata", {}))
        metadata_value = metadata.get("description")
        if isinstance(metadata_value, str):
            metadata_desc = metadata_value.strip()
        default_repr: str | None = None
        if field_default_factory is not MISSING:
            default_repr = "<factory>"
        elif field_default is not MISSING:
            default_repr = repr(field_default)
        fields.append(
            DocField(
                name=field_name,
                type_repr=_annotation_to_string(parsed_field_type),
                description=description or metadata_desc,
                required=field_default is MISSING and field_default_factory is MISSING,
                default_repr=default_repr,
            )
        )
    return tuple(fields)


def _parse_description(annotation: object) -> tuple[object | None, str | None]:
    if annotation is inspect.Signature.empty:
        return None, None
    if get_origin(annotation) is Annotated:
        args = get_args(annotation)
        parsed = args[0] if args else None
        for metadata in cast(tuple[object, ...], args[1:]):
            if isinstance(metadata, FieldInfo) and metadata.description:
                return parsed, metadata.description.strip()
            if isinstance(metadata, str) and metadata.strip():
                return parsed, metadata.strip()
        return parsed, None
    return annotation, None


def _annotation_to_string(annotation: object | None) -> str:
    if annotation is None:
        return ""
    if get_origin(annotation) is Annotated:
        args = get_args(annotation)
        return _annotation_to_string(args[0] if args else None)
    try:
        return inspect.formatannotation(annotation)
    except Exception:
        return repr(annotation)


def _resolve_summary(marker: DocMarker, obj: object, _import_path: str) -> str:
    if marker.summary.strip():
        return marker.summary.strip()
    doc = _get_own_docstring(obj)
    if doc is None or not doc.strip():
        return ""
    return inspect.cleandoc(doc).strip().splitlines()[0].strip()


def _get_own_docstring(obj: object) -> str | None:
    """获取对象自身的 docstring，不继承父类。"""
    if inspect.isclass(obj):
        # 检查类自身是否有 __doc__，避免继承自 BaseModel 等基类
        return obj.__dict__.get("__doc__")
    # 函数/方法通常不涉及复杂的继承 docstring 问题，直接 getattr 即可
    return getattr(obj, "__doc__", None)


def _resolve_docstring(obj: object, import_path: str) -> str:
    """解析并返回对象自身的 docstring，如果没有则返回“无”并打印警告。"""
    doc = _get_own_docstring(obj)
    if doc is None or not doc.strip():
        print(f"Warning: No docstring found for {import_path}")
        return "无"
    return inspect.cleandoc(doc)
