"""Settings the core services need. Built from app/config.py; plain dataclass, no env access."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CoreSettings:
    max_attachment_bytes: int = 50 * 1024 * 1024
    max_context_tokens: int = 6000
    max_output_tokens: int = 800
    daily_question_quota: int = 200
    rate_limit_per_minute: int = 300
    default_model: str = "default"
    allowed_models: tuple[str, ...] = ("default",)
    admin_emails: frozenset[str] = field(default_factory=frozenset)
    retrieval_k: int = 20
    answer_k: int = 8
    rrf_k: int = 60
    embed_batch_size: int = 16
