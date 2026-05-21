from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .qfaos import QFAOS

__all__ = ["QFAOS"]


def __getattr__(name: str) -> object:
    if name == "QFAOS":
        from .qfaos import QFAOS

        return QFAOS
    raise AttributeError(f"module 'src' has no attribute {name!r}")
