"""BlobStore port on an S3 bucket with versioning on.

``ref`` is the S3 ``VersionId``. ``delete`` adds a delete marker (older versions stay
recoverable until the lifecycle rule expires them); ``list_versions`` only reports the
versions written after the most recent delete marker, matching the local adapter.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from botocore.exceptions import ClientError

from app.core.errors import NotFoundError
from app.core.models import PresignedUpload, StoredBlob

UPLOAD_EXPIRES = 900
DOWNLOAD_EXPIRES = 300
_MISSING = {"NoSuchKey", "NoSuchVersion", "404", "NotFound", "InvalidArgument"}


def _code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


class S3BlobStore:
    def __init__(self, client: Any, bucket: str) -> None:
        self.s3 = client
        self.bucket = bucket

    def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> StoredBlob:
        resp = self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        return StoredBlob(
            key=key,
            ref=str(resp.get("VersionId") or "null"),
            size=len(data),
            content_type=content_type,
            created_at=datetime.now(UTC),
        )

    def get(self, key: str, ref: str | None = None) -> bytes:
        kwargs: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
        if ref:
            kwargs["VersionId"] = ref
        try:
            body: bytes = self.s3.get_object(**kwargs)["Body"].read()
        except ClientError as exc:
            if _code(exc) in _MISSING:
                raise NotFoundError(f"blob {key} not found") from exc
            raise
        return body

    def head(self, key: str) -> StoredBlob | None:
        try:
            resp = self.s3.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if _code(exc) in _MISSING or exc.response.get("ResponseMetadata", {}).get(
                "HTTPStatusCode"
            ) in (404, 405):
                return None
            raise
        return StoredBlob(
            key=key,
            ref=str(resp.get("VersionId") or "null"),
            size=int(resp["ContentLength"]),
            content_type=str(resp.get("ContentType") or "application/octet-stream"),
            created_at=resp.get("LastModified"),
        )

    def list_versions(self, key: str) -> list[StoredBlob]:
        entries: list[tuple[datetime, int, str, dict[str, Any]]] = []
        paginator = self.s3.get_paginator("list_object_versions")
        order = 0
        for page in paginator.paginate(Bucket=self.bucket, Prefix=key):
            for kind in ("Versions", "DeleteMarkers"):
                for v in page.get(kind, []):
                    if v["Key"] == key:
                        entries.append((v["LastModified"], -order, kind, v))
                        order += 1
        # S3 lists versions newest first; keep that order for ties on LastModified.
        entries.sort(key=lambda e: (e[0], e[1]), reverse=True)
        result: list[StoredBlob] = []
        for _, _, kind, v in entries:
            if kind == "DeleteMarkers":
                break
            result.append(
                StoredBlob(
                    key=key,
                    ref=str(v["VersionId"]),
                    size=int(v.get("Size", 0)),
                    created_at=v["LastModified"],
                )
            )
        return result

    def delete(self, key: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=key)

    def presign_put(self, key: str, content_type: str, size: int) -> PresignedUpload:
        """A presigned POST whose policy pins the exact size and content type (S3 enforces both;
        a presigned PUT cannot enforce the length)."""
        post = self.s3.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", size, size],
            ],
            ExpiresIn=UPLOAD_EXPIRES,
        )
        return PresignedUpload(
            url=post["url"],
            method="POST",
            fields={k: str(v) for k, v in post["fields"].items()},
            key=key,
            expires_in=UPLOAD_EXPIRES,
        )

    def presign_get(
        self, key: str, ref: str | None = None, filename: str | None = None
    ) -> str | None:
        params: dict[str, Any] = {"Bucket": self.bucket, "Key": key}
        if ref:
            params["VersionId"] = ref
        if filename:
            params["ResponseContentDisposition"] = (
                f"attachment; filename*=UTF-8''{quote(filename, safe='')}"
            )
        url: str = self.s3.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=DOWNLOAD_EXPIRES
        )
        return url
