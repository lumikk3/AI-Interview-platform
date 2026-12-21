"""Redis TTL checkpoint saver 的最小集成测试（不依赖真实 Redis）。"""
from __future__ import annotations

from app.checkpoint import RedisTTLSaver
from app.config import Settings
from app.llm import LlmUnavailable
from app.orchestration.graph import OrchestrationNodes


class FakeRedis:
    def __init__(self):
        self.data: dict[str, bytes] = {}
        self.expires: dict[str, int] = {}

    def setex(self, key, ttl, value):
        self.data[key] = value
        self.expires[key] = ttl

    def get(self, key):
        return self.data.get(key)

    def delete(self, key):
        self.data.pop(key, None)
        self.expires.pop(key, None)

    def expire(self, key, ttl):
        if key in self.data:
            self.expires[key] = ttl
            return True
        return False

    def scan_iter(self, match=None):
        prefix = (match or "").removesuffix("*")
        return [key for key in self.data if key.startswith(prefix)]


class MissingLlm:
    async def invoke(self, **_kwargs):
        raise LlmUnavailable("测试未配置")


class EmptyMcp:
    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("mcp disabled")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("mcp disabled")


def _request() -> dict:
    return {
        "operation": "follow_up", "threadId": "redis:1", "useInterrupt": True,
        "followUp": {
            "role": "后端工程师", "jobDescription": "高并发",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": ""}],
            "round": 1, "ownerId": "owner-1",
        },
    }


async def test_checkpoint_survives_new_saver_and_resumes():
    fake = FakeRedis()
    first_saver = RedisTTLSaver(fake, ttl_seconds=60)
    first = OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp()).build(checkpointer=first_saver)
    config = {"configurable": {"thread_id": "redis:1"}}
    interrupted = await first.ainvoke({"request": _request()}, config=config)
    assert interrupted.get("__interrupt__")
    key = "orchestration:checkpoint:redis:1"
    assert key in fake.data
    assert fake.expires[key] == 60

    # 模拟进程重启：新建 saver，从 Redis 恢复同一个 thread
    second_saver = RedisTTLSaver(fake, ttl_seconds=60)
    second = OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp()).build(checkpointer=second_saver)
    from langgraph.types import Command
    resumed = await second.ainvoke(Command(resume="我会使用唯一键和状态机保证幂等。"), config=config)
    assert resumed["decision"]["followUp"]
    assert resumed["trace"][0].step == "supervise"


async def test_delete_thread_removes_redis_key_and_expiry_loses_checkpoint():
    fake = FakeRedis()
    saver = RedisTTLSaver(fake, ttl_seconds=60)
    graph = OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp()).build(checkpointer=saver)
    config = {"configurable": {"thread_id": "redis:2"}}
    await graph.ainvoke({"request": _request() | {"threadId": "redis:2"}}, config=config)
    assert fake.data

    saver.delete_thread("redis:2")
    assert not fake.data

    # 模拟 TTL 过期：恢复时找不到 checkpoint
    saver2 = RedisTTLSaver(fake, ttl_seconds=60)
    graph2 = OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp()).build(checkpointer=saver2)
    snapshot = await graph2.aget_state(config)
    assert not snapshot.values