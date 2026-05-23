from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, TypeVar

from pydantic import Field
from src.domain.doc_metadata import DOC_MARKER_ATTR, DocItemKind, DocMarker

F = TypeVar("F", bound=Callable[..., object])
C = TypeVar("C", bound=type[object])


def _attach_marker(target: object, marker: DocMarker) -> object:
    setattr(target, DOC_MARKER_ATTR, marker)
    return target


def _build_marker(
    *,
    id: str,
    kind: DocItemKind,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
    import_path_override: str | None = None,
    examples: tuple[str, ...] = (),
) -> DocMarker:
    return DocMarker(
        id=id,
        kind=kind,
        title=title,
        group=group,
        order=order,
        summary=summary.strip(),
        root_export=root_export,
        root_export_name=root_export_name,
        import_path_override=import_path_override,
        examples=examples,
    )


def _class_decorator(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
    kind: DocItemKind = DocItemKind.CLASS,
) -> Callable[[C], C]:
    marker = _build_marker(
        id=id,
        kind=kind,
        title=title,
        group=group,
        order=order,
        summary=summary,
        root_export=root_export,
        root_export_name=root_export_name,
    )

    def decorator(obj: C) -> C:
        _ = _attach_marker(obj, marker)
        return obj

    return decorator


def _function_decorator(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
    kind: DocItemKind = DocItemKind.FUNCTION,
    import_path_override: str | None = None,
    examples: tuple[str, ...] = (),
) -> Callable[[F], F]:
    marker = _build_marker(
        id=id,
        kind=kind,
        title=title,
        group=group,
        order=order,
        summary=summary,
        root_export=root_export,
        root_export_name=root_export_name,
        import_path_override=import_path_override,
        examples=examples,
    )

    def decorator(func: F) -> F:
        _ = _attach_marker(func, marker)
        return func

    return decorator


def _doc_cls(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
) -> Callable[[C], C]:
    return _class_decorator(
        id=id,
        title=title,
        group=group,
        order=order,
        summary=summary,
        root_export=root_export,
        root_export_name=root_export_name,
        kind=DocItemKind.CLASS,
    )


def _doc_method(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    examples: tuple[str, ...] = (),
) -> Callable[[F], F]:
    return _function_decorator(
        id=id,
        title=title,
        group=group,
        order=order,
        summary=summary,
        kind=DocItemKind.METHOD,
        examples=examples,
    )


def _doc_function(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
    examples: tuple[str, ...] = (),
) -> Callable[[F], F]:
    return _function_decorator(
        id=id,
        title=title,
        group=group,
        order=order,
        summary=summary,
        kind=DocItemKind.FUNCTION,
        root_export=root_export,
        root_export_name=root_export_name,
        examples=examples,
    )


def _doc_config(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
) -> Callable[[C], C]:
    return _class_decorator(
        id=id,
        title=title,
        group=group,
        order=order,
        summary=summary,
        root_export=root_export,
        root_export_name=root_export_name,
        kind=DocItemKind.CONFIG_MODEL,
    )


def _doc_decorator(
    *,
    id: str,
    title: str,
    group: str,
    order: int = 0,
    summary: str = "",
    root_export: bool = False,
    root_export_name: str | None = None,
    import_path_override: str | None = None,
    examples: tuple[str, ...] = (),
) -> Callable[[F], F]:
    return _function_decorator(
        id=id,
        title=title,
        group=group,
        order=order,
        summary=summary,
        kind=DocItemKind.DECORATOR_API,
        root_export=root_export,
        root_export_name=root_export_name,
        import_path_override=import_path_override,
        examples=examples,
    )


class QFAOSDocNamespace:
    """QFAOS 文档装饰器命名空间，包含 cls、method、function、config、decorator 五种显式标记入口。"""

    def cls(
        self,
        *,
        id: Annotated[str, Field(description="文档对象的全局唯一标识符")],
        title: Annotated[str, Field(description="文档展示标题")],
        group: Annotated[str, Field(description="文档所属分组")],
        order: Annotated[int, Field(description="分组内排序权重")] = 0,
        summary: Annotated[str, Field(description="对象摘要说明")] = "",
        root_export: Annotated[bool, Field(description="是否导出到项目根目录 __init__.py")] = False,
        root_export_name: Annotated[str | None, Field(description="导出到项目根目录时使用的名称")] = None,
    ) -> Annotated[Callable[[C], C], Field(description="一个用于标记公开类文档的装饰器")]:
        """显式标记要导出为公开类文档的类。"""
        return _doc_cls(
            id=id,
            title=title,
            group=group,
            order=order,
            summary=summary,
            root_export=root_export,
            root_export_name=root_export_name,
        )

    def method(
        self,
        *,
        id: Annotated[str, Field(description="文档对象的全局唯一标识符")],
        title: Annotated[str, Field(description="文档展示标题")],
        group: Annotated[str, Field(description="文档所属分组")],
        order: Annotated[int, Field(description="分组内排序权重")] = 0,
        summary: Annotated[str, Field(description="对象摘要说明")] = "",
        examples: Annotated[tuple[str, ...], Field(description="可选的示例代码片段列表")] = (),
    ) -> Annotated[Callable[[F], F], Field(description="一个用于标记公开方法文档的装饰器")]:
        """显式标记要导出为公开方法文档的方法。"""
        return _doc_method(
            id=id,
            title=title,
            group=group,
            order=order,
            summary=summary,
            examples=examples,
        )

    def function(
        self,
        *,
        id: Annotated[str, Field(description="文档对象的全局唯一标识符")],
        title: Annotated[str, Field(description="文档展示标题")],
        group: Annotated[str, Field(description="文档所属分组")],
        order: Annotated[int, Field(description="分组内排序权重")] = 0,
        summary: Annotated[str, Field(description="对象摘要说明")] = "",
        root_export: Annotated[bool, Field(description="是否导出到项目根目录 __init__.py")] = False,
        root_export_name: Annotated[str | None, Field(description="导出到项目根目录时使用的名称")] = None,
        examples: Annotated[tuple[str, ...], Field(description="可选的示例代码片段列表")] = (),
    ) -> Annotated[Callable[[F], F], Field(description="一个用于标记公开函数文档的装饰器")]:
        """显式标记普通函数 API。"""
        return _doc_function(
            id=id,
            title=title,
            group=group,
            order=order,
            summary=summary,
            root_export=root_export,
            root_export_name=root_export_name,
            examples=examples,
        )

    def config(
        self,
        *,
        id: Annotated[str, Field(description="文档对象的全局唯一标识符")],
        title: Annotated[str, Field(description="文档展示标题")],
        group: Annotated[str, Field(description="文档所属分组")],
        order: Annotated[int, Field(description="分组内排序权重")] = 0,
        summary: Annotated[str, Field(description="对象摘要说明")] = "",
        root_export: Annotated[bool, Field(description="是否导出到项目根目录 __init__.py")] = False,
        root_export_name: Annotated[str | None, Field(description="导出到项目根目录时使用的名称")] = None,
    ) -> Annotated[Callable[[C], C], Field(description="一个用于标记配置模型文档的装饰器")]:
        """显式标记配置模型文档。"""
        return _doc_config(
            id=id,
            title=title,
            group=group,
            order=order,
            summary=summary,
            root_export=root_export,
            root_export_name=root_export_name,
        )

    def decorator(
        self,
        *,
        id: Annotated[str, Field(description="文档对象的全局唯一标识符")],
        title: Annotated[str, Field(description="文档展示标题")],
        group: Annotated[str, Field(description="文档所属分组")],
        order: Annotated[int, Field(description="分组内排序权重")] = 0,
        summary: Annotated[str, Field(description="对象摘要说明")] = "",
        root_export: Annotated[bool, Field(description="是否导出到项目根目录 __init__.py")] = False,
        root_export_name: Annotated[str | None, Field(description="导出到项目根目录时使用的名称")] = None,
        import_path_override: Annotated[str | None, Field(description="强制指定文档中的导入路径")] = None,
        examples: Annotated[tuple[str, ...], Field(description="可选的示例代码片段列表")] = (),
    ) -> Annotated[Callable[[F], F], Field(description="一个用于标记修饰器 API 文档的装饰器")]:
        """显式标记修饰器 API 本身。"""
        return _doc_decorator(
            id=id,
            title=title,
            group=group,
            order=order,
            summary=summary,
            root_export=root_export,
            root_export_name=root_export_name,
            import_path_override=import_path_override,
            examples=examples,
        )


qfaos_doc = QFAOSDocNamespace()

_ = _attach_marker(
    qfaos_doc,
    _build_marker(
        id="qfaos_doc",
        kind=DocItemKind.NAMESPACE,
        title="qfaos_doc",
        group="修饰器与注册入口",
        order=10,
        summary="QFAOS 文档装饰器命名空间，包含 cls、method、function、config、decorator 五种显式标记入口。",
        root_export=True,
        root_export_name="qfaos_doc",
        import_path_override="src.domain.doc_decorators.qfaos_doc",
    ),
)

_ = _attach_marker(
    QFAOSDocNamespace.cls,
    _build_marker(
        id="qfaos_doc.cls",
        kind=DocItemKind.DECORATOR_API,
        title="qfaos_doc.cls",
        group="修饰器与注册入口",
        order=11,
        summary="显式标记要导出为公开类文档的类。",
        import_path_override="src.domain.doc_decorators.qfaos_doc.cls",
    ),
)
_ = _attach_marker(
    QFAOSDocNamespace.method,
    _build_marker(
        id="qfaos_doc.method",
        kind=DocItemKind.DECORATOR_API,
        title="qfaos_doc.method",
        group="修饰器与注册入口",
        order=12,
        summary="显式标记要导出为公开方法文档的方法。",
        import_path_override="src.domain.doc_decorators.qfaos_doc.method",
    ),
)
_ = _attach_marker(
    QFAOSDocNamespace.function,
    _build_marker(
        id="qfaos_doc.function",
        kind=DocItemKind.DECORATOR_API,
        title="qfaos_doc.function",
        group="修饰器与注册入口",
        order=13,
        summary="显式标记普通函数 API。",
        import_path_override="src.domain.doc_decorators.qfaos_doc.function",
    ),
)
_ = _attach_marker(
    QFAOSDocNamespace.config,
    _build_marker(
        id="qfaos_doc.config",
        kind=DocItemKind.DECORATOR_API,
        title="qfaos_doc.config",
        group="修饰器与注册入口",
        order=14,
        summary="显式标记配置模型文档。",
        import_path_override="src.domain.doc_decorators.qfaos_doc.config",
    ),
)
_ = _attach_marker(
    QFAOSDocNamespace.decorator,
    _build_marker(
        id="qfaos_doc.decorator",
        kind=DocItemKind.DECORATOR_API,
        title="qfaos_doc.decorator",
        group="修饰器与注册入口",
        order=15,
        summary="显式标记修饰器 API 本身。",
        import_path_override="src.domain.doc_decorators.qfaos_doc.decorator",
    ),
)

__all__ = ["qfaos_doc", "QFAOSDocNamespace"]
