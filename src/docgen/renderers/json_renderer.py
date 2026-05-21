from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from src.domain.doc_metadata import DocItem


def write_json_registry(output_path: Path, items: tuple[DocItem, ...]) -> None:
    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "items": [asdict(item) for item in items],
        "root_exports": [
            {
                "import_path": item.import_path,
                "export_name": item.root_export_name,
            }
            for item in items
            if item.root_export_name is not None
        ],
    }
    _ = output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
