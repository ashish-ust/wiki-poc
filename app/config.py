"""Runtime configuration (pydantic-settings). Every variable is prefixed ``WIKI_``.

See ``.env.example`` for the full list with comments.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.settings import CoreSettings

LOCAL_MODELS = {
    "local": "ollama:llama3.2",
    "extractive": "extractive:",
    "haiku": "anthropic:claude-haiku-4-5",
    "haiku-5.5": "anthropic:claude-haiku-5-5",
}
AWS_MODELS = {
    "nova-lite": "bedrock:apac.amazon.nova-lite-v1:0",
    "haiku": "bedrock:in.anthropic.claude-haiku-4-5-20251001-v1:0",
    "haiku-5.5": "bedrock:global.anthropic.claude-haiku-5-5",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WIKI_", env_file=".env", extra="ignore")

    runtime: Literal["local", "aws"] = "local"
    env: str = "dev"
    log_level: str = "INFO"
    log_json: bool = True

    # -------- local runtime
    data_dir: Path = Path("data")
    embedder: Literal["fastembed", "hash", "bedrock"] | None = None
    embed_model: str = "BAAI/bge-small-en-v1.5"
    ollama_url: str = "http://localhost:11434"
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    cookie_secure: bool = False
    use_system_certs: bool = True
    run_indexer: bool = True
    mcp_allowed_hosts: str = ""  # extra Host headers for /mcp, e.g. "wiki.tailnet.ts.net:*"

    # -------- models: alias -> "provider:model-id"
    models: dict[str, str] | None = None
    default_model: str | None = None

    # -------- AWS runtime
    aws_region: str = "ap-south-1"
    table_name: str = ""
    content_bucket: str = ""
    vector_bucket: str = ""
    vector_index: str = ""
    queue_url: str = ""
    cognito_user_pool_id: str = ""
    cognito_client_id: str = ""
    bedrock_embed_model: str = "amazon.titan-embed-text-v2:0"
    embed_dims: int = 1024
    fts_refresh_seconds: int = 60

    # -------- limits and guards
    max_attachment_mb: int = 50
    max_context_tokens: int = 6000
    max_output_tokens: int = 800
    daily_question_quota: int = 200
    rate_limit_per_minute: int = 300
    admin_emails: str = ""

    def resolved_models(self) -> dict[str, str]:
        if self.models:
            return dict(self.models)
        models = dict(AWS_MODELS if self.runtime == "aws" else LOCAL_MODELS)
        return models

    def resolved_default_model(self) -> str:
        if self.default_model:
            return self.default_model
        if self.runtime == "aws":
            return "nova-lite"
        return "local"

    def resolved_embedder(self) -> str:
        return self.embedder or ("bedrock" if self.runtime == "aws" else "fastembed")

    def core(self) -> CoreSettings:
        return CoreSettings(
            max_attachment_bytes=self.max_attachment_mb * 1024 * 1024,
            max_context_tokens=self.max_context_tokens,
            max_output_tokens=self.max_output_tokens,
            daily_question_quota=self.daily_question_quota,
            rate_limit_per_minute=self.rate_limit_per_minute,
            default_model=self.resolved_default_model(),
            allowed_models=tuple(self.resolved_models()),
            admin_emails=frozenset(
                e.strip().lower() for e in self.admin_emails.split(",") if e.strip()
            ),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
