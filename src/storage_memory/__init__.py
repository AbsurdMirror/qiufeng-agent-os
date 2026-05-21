from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .backends.in_memory import InMemoryHotMemoryStore
    from .exports import StorageMemoryExports
    from .bootstrap import initialize

__all__ = [
    "InMemoryHotMemoryStore",
    "StorageMemoryExports",
    "initialize",
]


def __getattr__(name: str) -> object:
    if name == "initialize":
        from .bootstrap import initialize

        return initialize
    if name == "InMemoryHotMemoryStore":
        from .backends.in_memory import InMemoryHotMemoryStore

        return InMemoryHotMemoryStore
    if name == "StorageMemoryExports":
        from .exports import StorageMemoryExports

        return StorageMemoryExports
    raise AttributeError(f"module 'src.storage_memory' has no attribute {name!r}")
