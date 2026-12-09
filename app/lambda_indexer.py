"""Indexer Lambda: consumes SQS index jobs (batch size 5, reserved concurrency 1).

Each job runs through ``IndexingService.handle``; the FTS file is uploaded once per batch.
Failed records are reported in ``batchItemFailures`` so only they are retried (DLQ after 3).
"""

from __future__ import annotations

import contextlib
from typing import Any

import structlog

from app.adapters.aws.sqs_queue import parse_job
from app.config import get_settings
from app.logging_setup import configure_logging
from app.wiring import Runtime, build_runtime

log = structlog.get_logger(__name__)
_runtime: Runtime | None = None


def runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        settings = get_settings()
        configure_logging(settings.log_level, settings.log_json)
        _runtime = build_runtime(settings)
    return _runtime


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    rt = runtime()
    index = rt.services.deps.index
    batch = getattr(index, "batch", None)
    failures: list[dict[str, str]] = []
    with batch() if callable(batch) else contextlib.nullcontext():
        for record in event.get("Records", []):
            message_id = str(record.get("messageId", ""))
            try:
                job = parse_job(record["body"])
                rt.services.indexing.handle(job)
            except Exception:
                log.exception("indexer.job_failed", message_id=message_id)
                failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}
