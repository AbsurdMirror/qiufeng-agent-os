import json
import os
import asyncio
from pathlib import Path
from collections.abc import Mapping
from typing import cast
from typing_extensions import override

from src.domain.context import (
    ContextBlock,
    ContextLoadRequest,
    ContextLoadResult,
    SystemPromptPart,
)
from src.domain.types import Serializable
from ..contracts.protocols import HotMemoryProtocol
from ..internal.keys import build_hot_key, build_state_key, build_sys_key


def _loads_serializable(raw: str) -> Serializable:
    res = cast(Serializable, json.loads(raw))
    return res

def _load_json_object_file(path: Path) -> dict[str, Serializable]:
    with open(path, "r", encoding="utf-8") as f:
        payload = cast(object, json.load(f))
    assert isinstance(payload, Mapping)
    payload_map = cast(Mapping[object, object], payload)
    normalized: dict[str, Serializable] = {}
    for key, value in payload_map.items():
        normalized[str(key)] = cast(Serializable, value)
    return normalized


class JSONLHotMemoryStore(HotMemoryProtocol):
    """基于 JSONL (JSON Lines) 文件的热记忆与状态存储实现。

    适用于本地开发环境，提供持久化能力而无需部署 Redis。
    """

    def __init__(
        self,
        base_dir: str | Path = ".storage",
        max_blocks: int | None = 10,
        max_tokens: int | None = None,
    ) -> None:
        """初始化 JSONLHotMemoryStore。"""
        if max_blocks is None and max_tokens is None:
            raise ValueError("At least one of max_blocks or max_tokens must be set")
            
        self.base_dir: Path = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.max_blocks: int | None = max_blocks
        self.max_tokens: int | None = max_tokens

    def _get_path_from_key(self, key: str) -> Path:
        """将 Redis 风格的 key 映射为本地文件路径。"""
        parts = key.split(":")
        if len(parts) >= 3:
            prefix, logic_id, session_id = parts[0], parts[1], parts[2]
            path = self.base_dir / prefix / logic_id / f"{session_id}.jsonl"
        else:
            path = self.base_dir / f"{key.replace(':', '_')}.jsonl"

        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @override
    async def append_context_block(
        self,
        logic_id: str,
        session_id: str,
        block: ContextBlock,
    ) -> None:
        """追加一条热记忆块到 JSONL 文件，并执行双重阈值裁剪。"""
        hot_key = build_hot_key(logic_id=logic_id, session_id=session_id)
        path = self._get_path_from_key(hot_key)
        payload = block.serialize()

        def _sync_append() -> None:
            # 1. 读取现有内容
            items: list[Serializable] = []
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            items.append(_loads_serializable(line))

            # 2. 追加
            items.append(payload)

            # 3. 双重裁剪
            # 3.1 按块数裁剪
            if self.max_blocks is not None and len(items) > self.max_blocks:
                items = items[-self.max_blocks :]

            # 3.2 按 Token 裁剪
            if self.max_tokens is not None:
                current_tokens = 0
                keep_index = len(items)
                for i in range(len(items) - 1, -1, -1):
                    item = items[i]
                    assert isinstance(item, Mapping)
                    token_count = item.get("token_count", None)
                    assert isinstance(token_count, int)
                    if current_tokens + token_count > self.max_tokens:
                        break
                    current_tokens += token_count
                    keep_index = i

                if keep_index > 0:
                    items = items[keep_index:]

            # 4. 写回
            with open(path, "w", encoding="utf-8") as f:
                for item in items:
                    _ = f.write(json.dumps(item, ensure_ascii=False) + "\n")

        await asyncio.to_thread(_sync_append)

    @override
    async def upsert_system_part(
        self,
        logic_id: str,
        session_id: str,
        part: SystemPromptPart,
    ) -> None:
        """更新系统提示词片段。"""
        sys_key = build_sys_key(logic_id=logic_id, session_id=session_id)
        path = self._get_path_from_key(sys_key).with_suffix(".json")

        def _sync_upsert() -> None:
            data: dict[str, Serializable] = {}
            if path.exists():
                data = _load_json_object_file(path)
            data[part.source] = part.serialize()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

        await asyncio.to_thread(_sync_upsert)

    @override
    async def read_context_snapshot(
        self,
        request: ContextLoadRequest,
    ) -> ContextLoadResult:
        """读取上下文快照。"""
        hot_key = build_hot_key(logic_id=request.logic_id, session_id=request.session_id)
        path = self._get_path_from_key(hot_key)
        
        def _sync_load() -> ContextLoadResult:
            # 加载历史块
            history_blocks: list[ContextBlock] = []
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                current_tokens = 0
                kept_blocks: list[ContextBlock] = []
                for line in reversed(lines):
                    if not line.strip():
                        continue
                    block = ContextBlock.deserialize(_loads_serializable(line))
                    if current_tokens + block.token_count > request.max_loaded_tokens:
                        break
                    current_tokens += block.token_count
                    kept_blocks.insert(0, block)
                history_blocks = kept_blocks
            
            # 加载系统片段
            sys_key = build_sys_key(logic_id=request.logic_id, session_id=request.session_id)
            sys_path = self._get_path_from_key(sys_key).with_suffix(".json")
            system_parts: list[SystemPromptPart] = []
            if sys_path.exists():
                data = _load_json_object_file(sys_path)
                system_parts = [SystemPromptPart.deserialize(raw) for raw in data.values()]
            
            return ContextLoadResult(
                system_parts=tuple(system_parts),
                history_blocks=tuple(history_blocks)
            )

        return await asyncio.to_thread(_sync_load)

    @override
    async def delete_context_history(self, logic_id: str, session_id: str) -> None:
        """删除会话历史文件。"""
        hot_key = build_hot_key(logic_id=logic_id, session_id=session_id)
        path = self._get_path_from_key(hot_key)
        sys_key = build_sys_key(logic_id=logic_id, session_id=session_id)
        sys_path = self._get_path_from_key(sys_key).with_suffix(".json")

        def _sync_delete() -> None:
            if path.exists():
                os.remove(path)
            if sys_path.exists():
                os.remove(sys_path)

        await asyncio.to_thread(_sync_delete)

    @override
    async def persist_runtime_state(
        self,
        logic_id: str,
        session_id: str,
        state: Mapping[str, Serializable],
    ) -> dict[str, Serializable]:
        """持久化运行时状态。"""
        state_key = build_state_key(logic_id=logic_id, session_id=session_id)
        path = self._get_path_from_key(state_key).with_suffix(".json")
        payload = dict(state)

        def _sync_persist() -> dict[str, Serializable]:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return payload

        return await asyncio.to_thread(_sync_persist)

    @override
    async def load_runtime_state(self, logic_id: str, session_id: str) -> dict[str, Serializable]:
        """加载运行时状态。"""
        state_key = build_state_key(logic_id=logic_id, session_id=session_id)
        path = self._get_path_from_key(state_key).with_suffix(".json")

        def _sync_load() -> dict[str, Serializable]:
            if not path.exists():
                return {}
            loaded = _load_json_object_file(path)
            return loaded

        return await asyncio.to_thread(_sync_load)
