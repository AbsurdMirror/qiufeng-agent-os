from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from src.domain.doc_metadata import DocCallable, DocField, DocItem


GROUP_FILE_NAMES: dict[str, str] = {
    "总览": "01_API总览.md",
    "核心类": "02_核心类.md",
    "执行上下文": "03_执行上下文.md",
    "配置类": "04_配置类.md",
    "修饰器与注册入口": "05_修饰器与注册入口.md",
}


def render_markdown_files(items: tuple[DocItem, ...]) -> dict[str, str]:
    grouped: dict[str, list[DocItem]] = defaultdict(list)
    for item in items:
        grouped[item.group].append(item)
    pages: dict[str, str] = {
        GROUP_FILE_NAMES["总览"]: _render_overview_page(grouped),
    }
    for group, file_name in GROUP_FILE_NAMES.items():
        if group == "总览":
            continue
        group_items = sorted(grouped.get(group, []), key=lambda item: (item.order, item.import_path))
        pages[file_name] = _render_group_page(group, tuple(group_items))
    return pages


def write_markdown_files(output_dir: Path, items: tuple[DocItem, ...]) -> None:
    for file_name, content in render_markdown_files(items).items():
        _ = (output_dir / file_name).write_text(content, encoding="utf-8")


def _render_group_page(group: str, items: tuple[DocItem, ...]) -> str:
    lines: list[str] = [f"# {group}", ""]
    if not items:
        lines.extend(["当前分组暂无导出对象。", ""])
        return "\n".join(lines)
    for item in items:
        lines.extend(_render_item(item))
    return "\n".join(lines).rstrip() + "\n"


def _render_overview_page(grouped: dict[str, list[DocItem]]) -> str:
    lines: list[str] = [
        "# API 总览",
        "",
        "本目录由 QFAOS 自动文档工具生成，内容直接来自显式文档装饰器、类型注解和字段描述。",
        "",
        "## 分组索引",
        "",
    ]
    for group, file_name in GROUP_FILE_NAMES.items():
        if group == "总览":
            continue
        group_items = sorted(grouped.get(group, []), key=lambda item: (item.order, item.import_path))
        lines.append(f"- [{group}](./{file_name})")
        if not group_items:
            lines.append("  - 当前分组暂无导出对象。")
            continue
        for item in group_items:
            lines.append(f"  - `{item.title}`: `{item.import_path}`")
    lines.append("")
    return "\n".join(lines)


def _render_item(item: DocItem) -> list[str]:
    lines = [f"## {item.title}", ""]
    if item.summary:
        lines.extend([item.summary, ""])
    lines.extend(
        [
            f"- 标识符：`{item.id}`",
            f"- 类型：`{item.kind.value}`",
            f"- 导入路径：`{item.import_path}`",
        ]
    )
    if item.root_export_name:
        lines.append(f"- 根入口导出名：`{item.root_export_name}`")
    lines.append("")
    if item.docstring:
        lines.extend(["### Docstring", "", item.docstring, ""])
    if item.callable_info is not None:
        lines.extend(_render_callable(item.callable_info))
    if item.fields:
        lines.extend(_render_fields("字段", item.fields))
    for method in item.methods:
        lines.extend([f"### 方法：`{method.title}`", ""])
        if method.summary:
            lines.extend([method.summary, ""])
        if method.callable_info is not None:
            lines.extend(_render_callable(method.callable_info, level=4))
    if item.examples:
        lines.extend(["### 示例", ""])
        for example in item.examples:
            lines.extend(["```python", example, "```", ""])
    return lines


def _render_callable(callable_info: DocCallable, level: int = 3) -> list[str]:
    header = "#" * level
    lines = [f"{header} 签名", "", "```python", callable_info.signature, "```", ""]
    if callable_info.parameters:
        lines.extend(_render_fields("参数", callable_info.parameters, level=level))
    if callable_info.return_type_repr or callable_info.return_description:
        lines.extend(
            [
                f"{header} 返回值",
                "",
                f"- 类型：`{callable_info.return_type_repr or ''}`",
                f"- 说明：{callable_info.return_description or '未提供'}",
                "",
            ]
        )
    if callable_info.input_schema:
        lines.extend(
            [
                f"{header} 输入 Schema",
                "",
                "```json",
                json.dumps(
                    callable_info.input_schema,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                ),
                "```",
                "",
            ]
        )
    if callable_info.output_schema:
        lines.extend(
            [
                f"{header} 输出 Schema",
                "",
                "```json",
                json.dumps(
                    callable_info.output_schema,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                ),
                "```",
                "",
            ]
        )
    return lines


def _render_fields(
    title: str,
    fields: tuple[DocField, ...],
    level: int = 3,
) -> list[str]:
    header = "#" * level
    lines = [
        f"{header} {title}",
        "",
        "| 名称 | 类型 | 必填 | 默认值 | 说明 |",
        "| :--- | :--- | :---: | :--- | :--- |",
    ]
    for field in fields:
        lines.append(
            f"| `{field.name}` | `{field.type_repr}` | {'是' if field.required else '否'} | `{field.default_repr or ''}` | {field.description or '未提供'} |"
        )
    lines.append("")
    return lines
