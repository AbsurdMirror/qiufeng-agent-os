from collections.abc import Sequence
import re
from pathlib import Path
from ..core import PolicyDecision, SyncSecureAction, create_sync_secure_action, SecurityError

class SecureFileSystem:
    """
    内置文件系统安全原语。
    限制文件读写操作必须在指定的 working_dir 内，防止路径穿越。
    """
    working_dir: Path
    blacklist_patterns: list[re.Pattern[str]]
    whitelist_patterns: list[re.Pattern[str]]
    read_text: SyncSecureAction[str]
    write_text: SyncSecureAction[None]

    def __init__(
        self, 
        working_dir: str | Path,
        blacklist_patterns: Sequence[str | re.Pattern[str]] | None = None,
        whitelist_patterns: Sequence[str | re.Pattern[str]] | None = None
    ):
        self.working_dir = Path(working_dir).resolve()
        
        self.blacklist_patterns = []
        if blacklist_patterns:
            for p in blacklist_patterns:
                self.blacklist_patterns.append(re.compile(p) if isinstance(p, str) else p)
                
        self.whitelist_patterns = []
        if whitelist_patterns:
            for p in whitelist_patterns:
                self.whitelist_patterns.append(re.compile(p) if isinstance(p, str) else p)

        self.read_text = create_sync_secure_action(
            self._read_text_action,
            self._read_text_policy,
        )
        self.write_text = create_sync_secure_action(
            self._write_text_action,
            self._write_text_policy,
        )

    def _resolve(self, path: str | Path) -> Path:
        try:
            return (self.working_dir / path).resolve()
        except Exception as e:
            raise SecurityError(f"Invalid path: {e}")

    def _decide(self, target: Path, mode: str) -> tuple[PolicyDecision, str]:
        target_str = str(target)
        for pattern in self.blacklist_patterns:
            if pattern.match(target_str):
                return PolicyDecision.DENY, f"Access denied to sensitive path: {target_str}"
        for pattern in self.whitelist_patterns:
            if pattern.match(target_str):
                return PolicyDecision.ALLOW, "Allowed by whitelist."
        return PolicyDecision.REQUIRE_TICKET, f"Access to path '{target_str}' (mode: {mode}) requires user approval."

    def _read_text_policy(self, path: str | Path) -> tuple[PolicyDecision, str]:
        target = self._resolve(path)
        return self._decide(target, "r")

    def _read_text_action(self, path: str | Path) -> str:
        target = self._resolve(path)
        return target.read_text(encoding="utf-8")

    def _write_text_policy(self, path: str | Path, _content: str) -> tuple[PolicyDecision, str]:
        target = self._resolve(path)
        return self._decide(target, "w")

    def _write_text_action(self, path: str | Path, content: str) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        _ = target.write_text(content, encoding="utf-8")
