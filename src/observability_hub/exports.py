from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .record.recording import LogLevel
from .coloring.request_coloring import RequestColoringContext, RequestColoringState
from .jsonl.storage import JSONLStorageEngine
from .cli.tailer import CLILogTailer


@dataclass(frozen=True)
class ObservabilityHubExports:
    layer: str
    status: str
    trace_id_generator: Callable[[], str]
    record: Callable[[str, Mapping[str, object] | str | object, LogLevel | str], None]
    is_request_colored: Callable[[RequestColoringContext, RequestColoringState | None], bool]
    jsonl_storage: JSONLStorageEngine | None = None
    cli_logger: CLILogTailer | None = None
