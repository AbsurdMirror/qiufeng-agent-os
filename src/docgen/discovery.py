from __future__ import annotations

from src.domain.doc_metadata import DocItem
from src.domain.doc_registry import discover_doc_targets
from src.domain.translators.doc_translator import DocTranslator


def build_doc_items() -> tuple[DocItem, ...]:
    items = [DocTranslator.target_to_doc_item(target) for target in discover_doc_targets()]
    items.sort(key=lambda item: (item.group, item.order, item.import_path))
    return tuple(items)
