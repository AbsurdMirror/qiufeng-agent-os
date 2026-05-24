from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass


@dataclass(frozen=True)
class BestPracticeItem:
    title: str
    file_path: Path
    relative_path: str


def process_best_practices(base_dir: Path) -> list[BestPracticeItem]:
    """
    处理最佳实践文件夹下的 md 文件，进行格式检查并返回有效条目列表。
    """
    bp_dir = base_dir / "最佳实践"
    if not bp_dir.exists() or not bp_dir.is_dir():
        return []

    valid_items: list[BestPracticeItem] = []
    
    # 遍历文件夹下的所有 .md 文件
    for file in sorted(bp_dir.glob("*.md")):
        # 忽略索引文件本身（如果已存在）
        if file.name in ("README.md", "index.md", "00_最佳实践目录.md"):
            continue

        with open(file, "r", encoding="utf-8") as f:
            first_line = f.readline().strip()

        # 1. 检查第一行是否为二级标题
        if not first_line.startswith("## "):
            print(f"ERROR: 文件 {file.name} 的第一行必须是二级标题（## 开头）")
            continue

        # 提取标题内容
        title = first_line[3:].strip()
        filename_without_ext = file.stem

        # 2. 检查标题内容是否与文件名一致
        if title != filename_without_ext:
            print(f"WARNING: 文件 {file.name} 的二级标题内容 '{title}' 与文件名不一致。将以标题为准。")

        valid_items.append(
            BestPracticeItem(
                title=title,
                file_path=file,
                relative_path=file.name
            )
        )

    return valid_items


def generate_best_practices_index(base_dir: Path, items: list[BestPracticeItem]) -> None:
    """
    生成最佳实践目录文件。
    """
    if not items:
        return

    index_file = base_dir / "最佳实践" / "00_最佳实践目录.md"
    
    lines = [
        "# 最佳实践目录",
        "",
        "本目录由 QFAOS 自动文档工具生成，收录了项目中所有符合规范的最佳实践文档。",
        "",
        "## 文档列表",
        ""
    ]
    
    for item in items:
        lines.append(f"- [{item.title}](./{item.relative_path})")
    
    lines.append("")
    
    _ = index_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成最佳实践目录：{index_file.name}")
