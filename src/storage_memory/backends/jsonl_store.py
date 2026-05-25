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
        base_dir: str | Path,
        max_tokens: int
    ) -> None:
        """初始化 JSONLHotMemoryStore。"""
        self.base_dir: Path = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.max_tokens: int = max_tokens

    def _get_path_from_key(self, type_: str, logic_id: str, session_id: str) -> Path:
        """将 Redis 风格的 key 映射为本地文件路径。"""
        path = self.base_dir / type_ / logic_id / f"{session_id}.jsonl"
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
        path = self._get_path_from_key("hot", logic_id, session_id)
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

            # 3. 裁剪逻辑 (按 Token 裁剪)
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
        path = self._get_path_from_key("system_parts", logic_id, session_id).with_suffix(".json")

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
        path = self._get_path_from_key("hot", request.logic_id, request.session_id)
        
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
            sys_path = self._get_path_from_key("system_parts", logic_id=request.logic_id, session_id=request.session_id).with_suffix(".json")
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
    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """删除会话历史文件。"""
        path = self._get_path_from_key("hot", logic_id=logic_id, session_id=session_id)
        sys_path = self._get_path_from_key("system_parts", logic_id=logic_id, session_id=session_id).with_suffix(".json")
        state_path = self._get_path_from_key("runtime_state", logic_id=logic_id, session_id=session_id).with_suffix(".json")

        def _sync_delete() -> None:
            if path.exists():
                os.remove(path)
            if sys_path.exists():
                os.remove(sys_path)
            if state_path.exists():
                os.remove(state_path)

        await asyncio.to_thread(_sync_delete)

    @override
    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """删除指定 block_id 之后的所有热记忆块。"""
        path = self._get_path_from_key("hot", logic_id=logic_id, session_id=session_id)

        def _sync_delete_after() -> None:
            if not path.exists():
                return
            kept_items: list[Serializable] = []
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    item = _loads_serializable(line)
                    assert isinstance(item, Mapping)
                    raw_block_id = item.get("block_id")
                    assert isinstance(raw_block_id, int)
                    if raw_block_id <= block_id:
                        kept_items.append(item)

            with open(path, "w", encoding="utf-8") as f:
                for item in kept_items:
                    _ = f.write(json.dumps(item, ensure_ascii=False) + "\n")

        await asyncio.to_thread(_sync_delete_after)

    @override
    async def delete_actor(self, logic_id: str) -> None:
        """删除指定 Actor (logic_id) 的所有数据。"""
        import shutil

        def _sync_delete_actor() -> None:
            # 这里的 logic_id 被映射到了子目录中
            prefixes = ["hot", "system_parts", "runtime_state"]
            for prefix in prefixes:
                actor_dir = self.base_dir / prefix / logic_id
                if actor_dir.exists() and actor_dir.is_dir():
                    shutil.rmtree(actor_dir)

        await asyncio.to_thread(_sync_delete_actor)

    @override
    async def persist_runtime_state(
        self,
        logic_id: str,
        session_id: str,
        state: Mapping[str, Serializable],
    ) -> dict[str, Serializable]:
        """持久化运行时状态。"""
        path = self._get_path_from_key("runtime_state", logic_id=logic_id, session_id=session_id).with_suffix(".json")
        payload = dict(state)

        def _sync_persist() -> dict[str, Serializable]:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return payload

        return await asyncio.to_thread(_sync_persist)

    @override
    async def load_runtime_state(self, logic_id: str, session_id: str) -> dict[str, Serializable]:
        """加载运行时状态。"""
        path = self._get_path_from_key("runtime_state", logic_id=logic_id, session_id=session_id).with_suffix(".json")

        def _sync_load() -> dict[str, Serializable]:
            if not path.exists():
                return {}
            loaded = _load_json_object_file(path)
            return loaded

        return await asyncio.to_thread(_sync_load)
