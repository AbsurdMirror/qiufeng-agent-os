from __future__ import annotations
import json
from collections.abc import Mapping
from typing import Protocol, TypeAlias, cast
from typing_extensions import override
from redis import Redis

from src.domain.context import (
    ContextBlock,
    ContextLoadRequest,
    ContextLoadResult,
    SystemPromptPart,
)
from src.domain.types import Serializable
from ..contracts.protocols import HotMemoryProtocol
from ..internal.keys import build_hot_key, build_state_key, build_sys_key


RedisRaw: TypeAlias = str | bytes | bytearray


class RedisClientProtocol(Protocol):
    async def rpush(self, key: str, value: str) -> int: ...
    async def lrange(self, key: str, start: int, stop: int) -> list[RedisRaw]: ...
    async def ltrim(self, key: str, start: int, stop: int) -> bool: ...
    async def hset(self, key: str, field: str, value: str) -> int: ...
    async def hgetall(self, key: str) -> dict[str, RedisRaw]: ...
    async def delete(self, key: str) -> int: ...
    async def set(self, key: str, value: str) -> bool: ...
    async def get(self, key: str) -> RedisRaw | None: ...


def _loads_serializable(raw: RedisRaw) -> Serializable:
    text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
    return cast(Serializable, json.loads(text))


def _loads_state(raw: RedisRaw) -> dict[str, Serializable]:
    payload = _loads_serializable(raw)
    assert isinstance(payload, Mapping)
    normalized: dict[str, Serializable] = {}
    for key, value in payload.items():
        normalized[str(key)] = cast(Serializable, value)
    return normalized


class RedisHotMemoryStore(HotMemoryProtocol):
    """基于 Redis 的热记忆与状态存储实现。

    该后端利用 Redis 的高效列表 (LIST)、哈希 (HASH) 和字符串 (STRING)
    结构，提供低延迟的对话上下文与运行时状态访问能力。
    """

    def __init__(
        self,
        redis_client: Redis[str],
        max_tokens: int,
    ) -> None:
        """初始化 RedisHotMemoryStore。"""
        self._redis: Redis[str] = redis_client
        self.max_tokens: int = max_tokens

    @override
    async def append_context_block(
        self,
        logic_id: str,
        session_id: str,
        block: ContextBlock,
    ) -> None:
        """追加一条热记忆块到 Redis，并同步进行双重阈值（块数与 Token）裁剪。"""
        hot_key = build_hot_key(logic_id=logic_id, session_id=session_id)
        
        # 1. 追加
        payload = json.dumps(block.serialize())
        _ = self._redis.rpush(hot_key, payload)

        # 2. 裁剪
        # 2.1 获取列表内容
        raw_items = self._redis.lrange(hot_key, 0, -1)
        items: list[dict[str, object]] = [
            cast(dict[str, object], _loads_serializable(item)) for item in raw_items
        ]

        # 2.2 裁剪计算 (按 Token 裁剪)
        keep_start = 0
        current_tokens = 0
        token_keep_index = len(items)
        for i in range(len(items) - 1, -1, -1):
            token_count = items[i].get("token_count", None)
            assert isinstance(token_count, int)
            if current_tokens + token_count > self.max_tokens:
                break
            current_tokens += token_count
            token_keep_index = i
        
        if token_keep_index > 0:
            keep_start = token_keep_index
        
        # 3. 执行物理裁剪
        if keep_start > 0:
            _ = self._redis.ltrim(hot_key, keep_start, -1)

    @override
    async def upsert_system_part(
        self,
        logic_id: str,
        session_id: str,
        part: SystemPromptPart,
    ) -> None:
        """更新系统提示词片段。"""
        sys_key = build_sys_key(logic_id=logic_id, session_id=session_id)
        payload = json.dumps(part.serialize())
        _ = self._redis.hset(sys_key, part.source, payload)

    @override
    async def read_context_snapshot(
        self,
        request: ContextLoadRequest,
    ) -> ContextLoadResult:
        """读取指定会话的上下文快照。"""
        hot_key = build_hot_key(
            logic_id=request.logic_id, session_id=request.session_id
        )
        
        # 加载历史块。
        # 这里按“最近 -> 更早”的顺序逆序累加 token，
        # 达到 max_loaded_tokens 后立即停止，保证 RuntimeContext 初始工作集受控。
        raw_items = self._redis.lrange(hot_key, 0, -1)
        current_tokens = 0
        kept_blocks: list[ContextBlock] = []
        for raw in reversed(raw_items):
            block = ContextBlock.deserialize(_loads_serializable(raw))
            if current_tokens + block.token_count > request.max_loaded_tokens:
                break
            current_tokens += block.token_count
            kept_blocks.insert(0, block)
        history_blocks = tuple(kept_blocks)

        # 加载系统片段
        sys_key = build_sys_key(logic_id=request.logic_id, session_id=request.session_id)
        raw_parts = self._redis.hgetall(sys_key)
        system_parts = tuple(
            SystemPromptPart.deserialize(_loads_serializable(raw))
            for raw in raw_parts.values()
        )

        return ContextLoadResult(
            system_parts=system_parts, history_blocks=history_blocks
        )

    @override
    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """删除会话历史。"""
        hot_key = build_hot_key(logic_id=logic_id, session_id=session_id)
        _ = self._redis.delete(hot_key)
        sys_key = build_sys_key(logic_id=logic_id, session_id=session_id)
        _ = self._redis.delete(sys_key)
        state_key = build_state_key(logic_id=logic_id, session_id=session_id)
        _ = self._redis.delete(state_key)

    @override
    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """删除指定 block_id 之后的所有热记忆块。"""
        hot_key = build_hot_key(logic_id=logic_id, session_id=session_id)
        raw_items = self._redis.lrange(hot_key, 0, -1)
        keep_end = -1
        for index, raw_item in enumerate(raw_items):
            item = _loads_serializable(raw_item)
            assert isinstance(item, Mapping)
            raw_block_id = item.get("block_id")
            assert isinstance(raw_block_id, int)
            if raw_block_id <= block_id:
                keep_end = index

        if keep_end >= 0:
            _ = self._redis.ltrim(hot_key, 0, keep_end)
            return

        _ = self._redis.delete(hot_key)

    @override
    async def delete_actor(self, logic_id: str) -> None:
        """删除指定 Actor (logic_id) 的所有数据。"""
        # 使用 SCAN 找到所有相关的 key
        patterns = [
            f"hot_memory:{logic_id}:*",
            f"system_parts:{logic_id}:*",
            f"runtime_state:{logic_id}:*",
        ]
        for pattern in patterns:
            cursor = 0
            while True:
                cursor, keys = self._redis.scan(cursor=cursor, match=pattern, count=100)
                if keys:
                    _ = self._redis.delete(*keys)
                if cursor == 0:
                    break

    @override
    async def persist_runtime_state(
        self,
        logic_id: str,
        session_id: str,
        state: Mapping[str, Serializable],
    ) -> dict[str, Serializable]:
        """持久化运行时状态。"""
        state_key = build_state_key(logic_id=logic_id, session_id=session_id)
        payload = dict(state)
        _ = self._redis.set(state_key, json.dumps(payload))
        return payload

    @override
    async def load_runtime_state(self, logic_id: str, session_id: str) -> dict[str, Serializable]:
        """加载运行时状态。"""
        state_key = build_state_key(logic_id=logic_id, session_id=session_id)
        raw_state = self._redis.get(state_key)
        if raw_state:
            return _loads_state(raw_state)
        return {}
