"""Python 编排外壳的运行时配置。"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PYTHON_", extra="ignore")

    orchestrator_host: str = "0.0.0.0"
    orchestrator_port: int = 8090
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "qwen-plus"
    llm_timeout_seconds: float = 3.0
    decision_timeout_seconds: float = 3.5

    # 独立 judge：必须与生成模型不同源；未配置时 full 只能 not_run。
    judge_base_url: str | None = None
    judge_api_key: str | None = None
    judge_model: str = "qwen-plus-judge"
    judge_timeout_seconds: float = 3.0
    judge_pass_score: float = 60.0
    # 评测/一致性场景可开启自一致性：同一输入采样 N 次取中位；默认 1 不影响在线链路。
    score_samples: int = 1
    # 评分量化步长；用于抵消 provider 在 temperature=0 下仍产生的抖动。
    score_quantum: int = 1
    # 一致性评测可开启 rubric 档位校准：把 overall/dimensions 对齐到 25/50/70/90 四档。
    score_bands: bool = False

    # 工具选择模式：static=改造前的确定性规则；llm=模型决定是否检索/检索什么。
    # 默认 static，线上行为与改造前逐字一致；llm 只在评测/灰度开启，失败自动回退。
    tool_selection: str = "static"

    mcp_transport: str = "streamable_http"
    mcp_server_url: str = "http://127.0.0.1:8088/mcp"
    mcp_stdio_command: str = "py"
    mcp_stdio_args: str = ""
    mcp_tool_timeout_seconds: float = 1.5
    java_backend_url: str = "http://127.0.0.1:8088"

    checkpointer: str = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"
    checkpoint_ttl_seconds: int = 3600
    log_level: str = "INFO"
    max_context_tokens: int = 4200


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

