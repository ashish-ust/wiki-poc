"""Attachments, draw.io diagrams, comments, export/import."""

from __future__ import annotations

import io
import zipfile
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import RedirectResponse, Response

from app.api.deps import PrincipalDep, ServicesDep
from app.api.schemas import CommentCreate, CommentPatch, DiagramPut, ImportResult, PresignBody
from app.core.errors import PayloadTooLargeError, ValidationError
from app.core.models import PresignedUpload, StoredBlob
from app.core.views import AttachmentView, CommentView, DiagramView

router = APIRouter(tags=["files"])
MAX_IMPORT_BYTES = 200 * 1024 * 1024


@router.get("/pages/{page_id}/attachments", response_model=list[AttachmentView])
def list_attachments(
    page_id: str, principal: PrincipalDep, services: ServicesDep
) -> list[AttachmentView]:
    return services.attachments.list_attachments(principal, page_id)


@router.post("/pages/{page_id}/attachments", response_model=AttachmentView, status_code=201)
async def upload_attachment(
    page_id: str,
    principal: PrincipalDep,
    services: ServicesDep,
    file: Annotated[UploadFile, File()],
) -> AttachmentView:
    limit = services.deps.settings.max_attachment_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise PayloadTooLargeError("attachment is larger than the configured limit")
    return services.attachments.upload(
        principal, page_id, file.filename or "upload", data, file.content_type
    )


@router.post("/pages/{page_id}/attachments/presign", response_model=PresignedUpload | None)
def presign_attachment(
    page_id: str, body: PresignBody, principal: PrincipalDep, services: ServicesDep
) -> PresignedUpload | None:
    """A direct-upload URL (AWS). ``null`` means use the multipart upload endpoint."""
    return services.attachments.presign(principal, page_id, body.name, body.content_type, body.size)


@router.post("/pages/{page_id}/attachments/{name}/complete", response_model=AttachmentView)
def complete_attachment(
    page_id: str, name: str, principal: PrincipalDep, services: ServicesDep
) -> AttachmentView:
    return services.attachments.complete(principal, page_id, name)


@router.get("/pages/{page_id}/attachments/{name}/versions", response_model=list[StoredBlob])
def list_attachment_versions(
    page_id: str, name: str, principal: PrincipalDep, services: ServicesDep
) -> list[StoredBlob]:
    return services.attachments.versions(principal, page_id, name)


@router.get("/pages/{page_id}/attachments/{name}", response_class=Response)
def download_attachment(
    page_id: str, name: str, principal: PrincipalDep, services: ServicesDep, ref: str | None = None
) -> Response:
    download = services.attachments.download(principal, page_id, name, ref)
    if download.redirect_url:
        return RedirectResponse(download.redirect_url, status_code=302)
    disposition = "inline" if download.inline else "attachment"
    headers = {
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        "Cache-Control": "private, max-age=60",
    }
    media_type = download.attachment.content_type if download.inline else "application/octet-stream"
    return Response(download.data or b"", media_type=media_type, headers=headers)


@router.delete("/pages/{page_id}/attachments/{name}", status_code=204)
def delete_attachment(
    page_id: str, name: str, principal: PrincipalDep, services: ServicesDep
) -> None:
    services.attachments.delete(principal, page_id, name)


@router.get("/pages/{page_id}/diagrams/{filename}", response_model=DiagramView)
def get_diagram(
    page_id: str, filename: str, principal: PrincipalDep, services: ServicesDep
) -> DiagramView:
    return services.attachments.get_diagram(principal, page_id, filename)


@router.put("/pages/{page_id}/diagrams/{filename}", response_model=DiagramView)
def put_diagram(
    page_id: str, filename: str, body: DiagramPut, principal: PrincipalDep, services: ServicesDep
) -> DiagramView:
    return services.attachments.put_diagram(principal, page_id, filename, body.xml, body.svg)


# ------------------------------------------------------------------ comments


@router.get("/pages/{page_id}/comments", response_model=list[CommentView])
def list_comments(
    page_id: str, principal: PrincipalDep, services: ServicesDep
) -> list[CommentView]:
    return services.comments.list_comments(principal, page_id)


@router.post("/pages/{page_id}/comments", response_model=CommentView, status_code=201)
def add_comment(
    page_id: str, body: CommentCreate, principal: PrincipalDep, services: ServicesDep
) -> CommentView:
    return services.comments.add(principal, page_id, body.text, body.anchor_text)


@router.patch("/pages/{page_id}/comments/{comment_id}", response_model=CommentView)
def resolve_comment(
    page_id: str,
    comment_id: str,
    body: CommentPatch,
    principal: PrincipalDep,
    services: ServicesDep,
) -> CommentView:
    return services.comments.set_resolved(principal, page_id, comment_id, body.resolved)


@router.delete("/pages/{page_id}/comments/{comment_id}", status_code=204)
def delete_comment(
    page_id: str, comment_id: str, principal: PrincipalDep, services: ServicesDep
) -> None:
    services.comments.delete(principal, page_id, comment_id)


# ------------------------------------------------------------------ export / import


def _zip_response(data: bytes, filename: str) -> Response:
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/pages/{page_id}/export", response_class=Response)
def export_page(page_id: str, principal: PrincipalDep, services: ServicesDep) -> Response:
    return _zip_response(
        services.portability.export_page(principal, page_id), f"page-{page_id}.zip"
    )


@router.get("/spaces/{key}/export", response_class=Response)
def export_space(key: str, principal: PrincipalDep, services: ServicesDep) -> Response:
    return _zip_response(services.portability.export_space(principal, key), f"{key.upper()}.zip")


@router.post("/spaces/{key}/import", response_model=ImportResult)
async def import_space(
    key: str,
    principal: PrincipalDep,
    services: ServicesDep,
    file: Annotated[UploadFile, File(description="A .zip of Markdown files")],
    prefix: Annotated[str, Form()] = "",
) -> ImportResult:
    data = await file.read(MAX_IMPORT_BYTES + 1)
    if len(data) > MAX_IMPORT_BYTES:
        raise PayloadTooLargeError("imports are limited to 200 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            files = {
                n: zf.read(n)
                for n in zf.namelist()
                if n.lower().endswith(".md") and n.startswith(prefix)
            }
    except zipfile.BadZipFile as exc:
        raise ValidationError("upload a .zip file") from exc
    report = services.portability.import_markdown(principal, key, files)
    return ImportResult(created=report.created, skipped=report.skipped)
