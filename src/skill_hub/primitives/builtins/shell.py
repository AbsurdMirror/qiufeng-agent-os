from collections.abc import Sequence
import subprocess
from pathlib import Path
from typing import cast
from typing_extensions import override

import bashlex # pyright: ignore[reportMissingTypeStubs]
import bashlex.ast as ast # pyright: ignore[reportMissingTypeStubs]

from ..core import PolicyDecision, SyncSecureAction, create_sync_secure_action

class SecureShell:
    """
    内置命令行安全原语。
    使用 bashlex 提取 base commands 进行黑白名单过滤。
    """
    working_dir: Path
    blacklist_cmds: set[str]
    whitelist_cmds: set[str]
    execute: SyncSecureAction[str]

    def __init__(
        self, 
        working_dir: str | Path,
        blacklist_cmds: Sequence[str] | None = None,
        whitelist_cmds: Sequence[str] | None = None
    ):
        self.working_dir = Path(working_dir).resolve()
        self.blacklist_cmds = set(blacklist_cmds) if blacklist_cmds else set()
        self.whitelist_cmds = set(whitelist_cmds) if whitelist_cmds else set()
        self.execute = create_sync_secure_action(
            self._execute_action,
            self._execute_policy,
        )

    def _extract_commands(self, command: str) -> list[str] | None:
        try:
            parts = cast(list[ast.node], bashlex.parse(command)) # pyright: ignore[reportUnknownMemberType]
        except Exception:
            return None
            
        cmds: list[str] = []
        class CommandVisitor(ast.nodevisitor):
            @override
            def visitcommand(self, n: ast.node, parts: list[ast.node]) -> None:
                for p in parts:
                    if p.kind == 'word': # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
                        cmds.append(p.word) # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
                        break
        visitor = CommandVisitor()
        for part in parts:
            visitor.visit(part) # pyright: ignore[reportUnknownMemberType]
            
        return cmds

    def _execute_policy(self, command: str) -> tuple[PolicyDecision, str]:
        if not command.strip():
            return PolicyDecision.DENY, "Empty command"

        base_cmds = self._extract_commands(command)
        if base_cmds is None:
            return PolicyDecision.REQUIRE_TICKET, f"Command '{command}' requires user approval to execute."

        for cmd in base_cmds:
            if cmd in self.blacklist_cmds:
                return PolicyDecision.DENY, f"Command '{cmd}' is blacklisted."

        if base_cmds and all(cmd in self.whitelist_cmds for cmd in base_cmds):
            return PolicyDecision.ALLOW, "Allowed by whitelist."

        return PolicyDecision.REQUIRE_TICKET, f"Command '{command}' requires user approval to execute."

    def _execute_action(self, command: str) -> str:
        try:
            result = subprocess.run(
                command,
                cwd=self.working_dir,
                capture_output=True,
                text=True,
                check=False,
                shell=True
            )
            if result.returncode != 0:
                return f"Error ({result.returncode}): {result.stderr}"
            return result.stdout
        except Exception as e:
            return f"Execution failed: {e}"
