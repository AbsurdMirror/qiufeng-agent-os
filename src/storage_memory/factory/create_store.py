import os

try:
    import redis
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    redis = None

from ..contracts.protocols import HotMemoryProtocol
from ..backends.in_memory import InMemoryHotMemoryStore
from ..backends.redis_store import RedisHotMemoryStore
from ..backends.jsonl_store import JSONLHotMemoryStore
from src.qfaos.config.memory import Memory, Backend


def create_store(config: Memory) -> HotMemoryProtocol:
    """
    根据配置创建存储后端，支持自动降级。
    
    降级策略：
    1. 显式指定 InMemory -> InMemory
    2. 显式指定 Jsonl -> JSONL
    3. 显式指定 Redis -> 尝试 Redis，失败则降级到 JSONL
    4. 未指定 -> 尝试 Redis -> 尝试 JSONL -> 降级到 InMemory
    """
    # 默认值
    backend = config.backend if config else None
    token_limit = config.load_context_token_count if config else 1_000_000
    redis_url = config.redis_url if config else os.environ.get("REDIS_URL")
    jsonl_dir = config.jsonl_storage_dir if config else os.environ.get("JSONL_STORAGE_DIR", ".storage")

    if backend == Backend.InMemory:
        print(f"Using InMemoryHotMemoryStore (token_limit={token_limit}).")
        return InMemoryHotMemoryStore(max_tokens=token_limit)

    if backend == Backend.Jsonl:
        print(f"Using JSONLHotMemoryStore at {jsonl_dir} (token_limit={token_limit}).")
        return JSONLHotMemoryStore(base_dir=jsonl_dir, max_tokens=token_limit)

    # 尝试 Redis (如果显式指定 Redis 或未指定)
    if backend == Backend.Redis or backend is None:
        resolved_url = redis_url or "redis://localhost:6379"
        try:
            if redis is None:
                raise ModuleNotFoundError("redis is not installed")
            client = redis.from_url(resolved_url, decode_responses=True)
            # 仅在连接成功时返回
            ping_result = client.ping()
            _ = ping_result
            print(f"Connected to Redis at {resolved_url}. Using RedisHotMemoryStore (token_limit={token_limit}).")
            return RedisHotMemoryStore(client, max_tokens=token_limit)
        except Exception as e:
            if backend == Backend.Redis:
                print(f"Redis connection failed ({e}). Falling back to JSONL.")
            else:
                pass # 静默尝试下一个

    # 尝试 JSONL (作为 Redis 的降级或默认选项)
    try:
        print(f"Using JSONLHotMemoryStore at {jsonl_dir} (Fallback, token_limit={token_limit}).")
        return JSONLHotMemoryStore(base_dir=jsonl_dir, max_tokens=token_limit)
    except Exception as e:
        print(f"JSONL initialization failed ({e}). Falling back to InMemory.")
        return InMemoryHotMemoryStore(max_tokens=token_limit)
