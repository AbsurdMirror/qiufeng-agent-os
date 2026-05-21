from __future__ import annotations

from pathlib import Path

from src.docgen.discovery import build_doc_items
from src.docgen.renderers.json_renderer import write_json_registry
from src.docgen.renderers.markdown_renderer import write_markdown_files
from src.docgen.root_init_renderer import write_root_init
from src.domain.doc_metadata import DocItem


def generate_docs(
    docs_dir: Path | None = None,
    json_path: Path | None = None,
    root_init_path: Path | None = None,
    clean_docs: bool = True,
) -> tuple[DocItem, ...]:
    repo_root = Path(__file__).resolve().parents[2]
    target_docs_dir = docs_dir or (repo_root / "docs" / "使用文档")
    target_json_path = json_path or (target_docs_dir / "_generated_api_registry.json")
    target_root_init = root_init_path or (repo_root / "__init__.py")
    target_docs_dir.mkdir(parents=True, exist_ok=True)
    if clean_docs:
        for child in target_docs_dir.iterdir():
            if child.is_file() and child.suffix in {".md", ".json"}:
                child.unlink()

    items = build_doc_items()
    write_markdown_files(target_docs_dir, items)
    write_json_registry(target_json_path, items)
    write_root_init(target_root_init, items)
    return items
