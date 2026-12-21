"""带 TTL 的 Redis checkpoint saver（只存单轮临时状态）。

不依赖 RedisJSON / RediSearch：把单个 thread 的内存 checkpoint 快照 pickle 后
SETEX 到 Redis。兼容普通 Redis 7/8；生产环境建议 Redis 8 / Redis Stack，但
本实现没有模块依赖，适合当前 Compose 的 redis:7.2-alpine。

注意：Redis 只保存 LangGraph 单轮临时状态，不保存业务答案、报告或题库。
"""
from __future__ import annotations

import pickle
from collections import defaultdict
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver


class RedisTTLSaver(InMemorySaver):
    """InMemorySaver + 按 thread 持久化到 Redis，并设置 TTL。"""

    KEY_PREFIX = "orchestration:checkpoint:"

    def __init__(self, client: Any, ttl_seconds: int = 3600):
        super().__init__()
        self.client = client
        self.ttl_seconds = max(1, int(ttl_seconds))

    def _key(self, thread_id: str) -> str:
        return f"{self.KEY_PREFIX}{thread_id}"

    def _load_thread(self, thread_id: str) -> None:
        if self.storage.get(thread_id):
            return
        raw = self.client.get(self._key(thread_id))
        if not raw:
            return
        try:
            snapshot = pickle.loads(raw)
        except (pickle.UnpicklingError, EOFError, AttributeError, ValueError):
            return
        self.storage[thread_id] = defaultdict(dict, snapshot.get("storage", {}))
        self.writes.update(snapshot.get("writes", {}))
        self.blobs.update(snapshot.get("blobs", {}))

    def _persist_thread(self, thread_id: str) -> None:
        snapshot = {
            "storage": {key: dict(value) for key, value in self.storage.get(thread_id, {}).items()},
            "writes": {key: value for key, value in self.writes.items() if key[0] == thread_id},
            "blobs": {key: value for key, value in self.blobs.items() if key[0] == thread_id},
        }
        self.client.setex(self._key(thread_id), self.ttl_seconds, pickle.dumps(snapshot))

    def _touch(self, thread_id: str) -> None:
        self.client.expire(self._key(thread_id), self.ttl_seconds)

    def get_tuple(self, config):
        thread_id = config["configurable"]["thread_id"]
        self._load_thread(thread_id)
        result = super().get_tuple(config)
        if result is not None:
            self._touch(thread_id)
        return result

    def put(self, config, checkpoint, metadata, new_versions):
        result = super().put(config, checkpoint, metadata, new_versions)
        self._persist_thread(config["configurable"]["thread_id"])
        return result

    def put_writes(self, config, writes, task_id, task_path: str = ""):
        super().put_writes(config, writes, task_id, task_path)
        self._persist_thread(config["configurable"]["thread_id"])

    def delete_thread(self, thread_id: str) -> None:
        super().delete_thread(thread_id)
        self.client.delete(self._key(thread_id))

    def list(self, config=None, *, filter=None, before=None, limit=None):
        if config is not None:
            self._load_thread(config["configurable"]["thread_id"])
        else:
            for key in self.client.scan_iter(match=f"{self.KEY_PREFIX}*"):
                thread_id = key.decode() if isinstance(key, bytes) else str(key)
                self._load_thread(thread_id.removeprefix(self.KEY_PREFIX))
        yield from super().list(config, filter=filter, before=before, limit=limit)