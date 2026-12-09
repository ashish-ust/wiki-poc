"""Queue port on an SQS standard queue (consumed by the indexer Lambda; DLQ after 3 tries)."""

from __future__ import annotations

from typing import Any

from app.core.models import IndexJob


class SqsQueue:
    def __init__(self, client: Any, queue_url: str) -> None:
        self.sqs = client
        self.queue_url = queue_url

    def enqueue(self, job: IndexJob) -> None:
        self.sqs.send_message(QueueUrl=self.queue_url, MessageBody=job.model_dump_json())


def parse_job(body: str) -> IndexJob:
    return IndexJob.model_validate_json(body)
