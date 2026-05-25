import sqlite3
import json
import asyncio
from pathlib import Path
from typing import cast
from typing_extensions import override

from src.domain.context import ContextBlock
from src.domain.types import Serializable
from src.storage_memory.contracts.protocols import ColdMemoryProtocol


class SQLiteColdMemory(ColdMemoryProtocol):
    """基于 SQLite 的冷记忆（归档）后端。

    负责将所有对话上下文块持久化到本地数据库，不进行裁剪，作为兜底归档。
    冷记忆用于长期存储，支持后续的审计、重放或离线分析。

    Attributes:
        db_path: SQLite 数据库文件的路径。
    """

    def __init__(self, db_path: str | Path = ".storage/cold_memory.db") -> None:
        """初始化 SQLiteColdMemory。

        Args:
            db_path: 数据库文件路径，默认为 ".storage/cold_memory.db"。
        """
        self.db_path: Path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        """初始化数据库表结构。

        创建 context_archives 表，用于存储序列化后的上下文块。
        """
        with sqlite3.connect(self.db_path) as conn:
            _ = conn.execute("""
                CREATE TABLE IF NOT EXISTS context_archives (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    logic_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    block_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            _ = conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_session ON context_archives(logic_id, session_id)"
            )
            conn.commit()

    @override
    async def archive_block(
        self,
        logic_id: str,
        session_id: str,
        block: ContextBlock,
    ) -> None:
        """归档一个上下文块。

        Args:
            logic_id: 业务逻辑 ID。
            session_id: 会话 ID。
            block: 要归档的上下文块对象。
        """
        payload = block.serialize()

        def _sync_insert() -> None:
            with sqlite3.connect(self.db_path) as conn:
                _ = conn.execute(
                    """
                    INSERT INTO context_archives (logic_id, session_id, 
                    block_id, kind, payload_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        logic_id,
                        session_id,
                        block.block_id,
                        block.kind,
                        json.dumps(payload, ensure_ascii=False),
                    ),
                )
                conn.commit()

        await asyncio.to_thread(_sync_insert)

    @override
    async def get_facts(self, logic_id: str, actor_id: str) -> dict[str, Serializable]:
        """【预留】从冷记忆中提取事实。

        Args:
            logic_id: 业务逻辑 ID。
            actor_id: 统一主体 ID。

        Returns:
            提取的事实字典，当前版本返回空。
        """
        # 暂时返回空，后续可接入 LLM 提取逻辑
        return {}

    @override
    async def delete_session(self, logic_id: str, session_id: str) -> None:
        """清理指定会话的冷记忆。"""

        def _sync_delete() -> None:
            with sqlite3.connect(self.db_path) as conn:
                _ = conn.execute(
                    """
                    DELETE FROM context_archives
                    WHERE logic_id = ? AND session_id = ?
                    """,
                    (logic_id, session_id),
                )
                conn.commit()

        await asyncio.to_thread(_sync_delete)

    @override
    async def delete_blocks_after(self, logic_id: str, session_id: str, block_id: int) -> None:
        """清理指定 block_id 之后的冷记忆。"""

        def _sync_delete_after() -> None:
            with sqlite3.connect(self.db_path) as conn:
                _ = conn.execute(
                    """
                    DELETE FROM context_archives
                    WHERE logic_id = ? AND session_id = ? AND block_id > ?
                    """,
                    (logic_id, session_id, block_id),
                )
                conn.commit()

        await asyncio.to_thread(_sync_delete_after)

    @override
    async def delete_actor(self, logic_id: str) -> None:
        """清理指定 Actor (logic_id) 的所有冷记忆。"""

        def _sync_delete_actor() -> None:
            with sqlite3.connect(self.db_path) as conn:
                _ = conn.execute(
                    """
                    DELETE FROM context_archives
                    WHERE logic_id = ?
                    """,
                    (logic_id,),
                )
                conn.commit()

        await asyncio.to_thread(_sync_delete_actor)

    async def query_history(
        self,
        logic_id: str,
        session_id: str,
        limit: int = 100,
    ) -> list[dict[str, Serializable]]:
        """查询归档的历史记录（内部或调试使用）。

        Args:
            logic_id: 业务逻辑 ID。
            session_id: 会话 ID。
            limit: 返回记录的最大数量。

        Returns:
            包含历史记录详情的列表。
        """

        def _sync_query() -> list[dict[str, Serializable]]:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    SELECT block_id, kind, payload_json, created_at 
                    FROM context_archives 
                    WHERE logic_id = ? AND session_id = ? 
                    ORDER BY id ASC 
                    LIMIT ?
                    """,
                    (logic_id, session_id, limit),
                )
                rows = cast(list[tuple[int, str, str, str]], cursor.fetchall())
                return [
                    {
                        "block_id": row[0],
                        "kind": row[1],
                        "payload_json": row[2],
                        "created_at": row[3],
                    }
                    for row in rows
                ]

        return await asyncio.to_thread(_sync_query)
