from __future__ import annotations

from typing import TYPE_CHECKING

from src.domain.doc_decorators import qfaos_doc
from src.domain.decorators import qfaos_pytool
from .errors import (
    QFAError,
    QFAInvalidConfigError,
    QFAUnsupportedChannelError,
    QFAUnsupportedModelError,
)

if TYPE_CHECKING:
    from .qfaos import QFAOS

__all__ = [
    "QFAOS",
    "QFAError",
    "QFAInvalidConfigError",
    "QFAUnsupportedChannelError",
    "QFAUnsupportedModelError",
    "qfaos_doc",
    "qfaos_pytool",
]


def __getattr__(name: str) -> object:
    if name == "QFAOS":
        from .qfaos import QFAOS

        return QFAOS
    raise AttributeError(f"module 'src.qfaos' has no attribute {name!r}")
