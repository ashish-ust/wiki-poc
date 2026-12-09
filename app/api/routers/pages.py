"""Pages, versions, drafts, locks, backlinks, labels."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query

from app.api.deps import PrincipalDep, ServicesDep
from app.api.schemas import (
    DraftPut,
    LabelsPut,
    PageCopy,
    PageCreate,
    PageMove,
    PageUpdate,
    PublishBody,
    RestoreBody,
)
from app.core.views import (
    DraftView,
    LabelCount,
    LockStatus,
    PageDetail,
    PageSummary,
    UpdateResult,
    VersionDetail,
    VersionView,
)

router = APIRouter(tags=["pages"])


@router.post("/pages", response_model=UpdateResult, status_code=201)
def create_page(body: PageCreate, principal: PrincipalDep, services: ServicesDep) -> UpdateResult:
    return services.pages.create(
        principal,
        body.space_key,
        body.title,
        body.markdown,
        parent_id=body.parent_id,
        labels=body.labels,
        message=body.message,
    )


@router.get("/pages/by-path", response_model=PageDetail)
def get_page_by_path(
    principal: PrincipalDep,
    services: ServicesDep,
    path: str = Query(..., examples=["PROJ/Parent/Child"]),
    version: int | None = None,
) -> PageDetail:
    return services.pages.get_by_path(principal, path, version)


@router.get("/pages/lookup", response_model=list[PageSummary])
def lookup_pages(
    principal: PrincipalDep,
    services: ServicesDep,
    q: str = "",
    space: str | None = None,
    limit: int = Query(10, ge=1, le=50),
) -> list[PageSummary]:
    return services.pages.lookup(principal, q, space, limit)


@router.get("/recent", response_model=list[PageSummary])
def list_recent_changes(
    principal: PrincipalDep,
    services: ServicesDep,
    since: datetime | None = None,
    space: str | None = None,
    limit: int = Query(20, ge=1, le=100),
) -> list[PageSummary]:
    return services.pages.recent(principal, since=since, space_key=space, limit=limit)


@router.get("/pages/{page_id}", response_model=PageDetail)
def get_page(
    page_id: str, principal: PrincipalDep, services: ServicesDep, version: int | None = None
) -> PageDetail:
    return services.pages.get(principal, page_id, version)


@router.put("/pages/{page_id}", response_model=UpdateResult)
def update_page(
    page_id: str, body: PageUpdate, principal: PrincipalDep, services: ServicesDep
) -> UpdateResult:
    return services.pages.update(
        principal,
        page_id,
        body.markdown,
        body.base_version,
        mode=body.mode,
        section_heading=body.section_heading,
        message=body.message,
        title=body.title,
    )


@router.delete("/pages/{page_id}", status_code=204)
def delete_page(page_id: str, principal: PrincipalDep, services: ServicesDep) -> None:
    services.pages.delete(principal, page_id)


@router.post("/pages/{page_id}/move", response_model=PageSummary)
def move_page(
    page_id: str, body: PageMove, principal: PrincipalDep, services: ServicesDep
) -> PageSummary:
    return services.pages.move(
        principal,
        page_id,
        parent_id=body.parent_id,
        before_id=body.before_id,
        after_id=body.after_id,
    )


@router.post("/pages/{page_id}/copy", response_model=UpdateResult, status_code=201)
def copy_page(
    page_id: str, body: PageCopy, principal: PrincipalDep, services: ServicesDep
) -> UpdateResult:
    return services.pages.copy(
        principal,
        page_id,
        target_space_key=body.target_space_key,
        parent_id=body.parent_id,
        title=body.title,
    )


@router.put("/pages/{page_id}/labels", response_model=PageSummary)
def set_labels(
    page_id: str, body: LabelsPut, principal: PrincipalDep, services: ServicesDep
) -> PageSummary:
    return services.pages.set_labels(principal, page_id, body.labels)


@router.get("/pages/{page_id}/backlinks", response_model=list[PageSummary])
def list_backlinks(
    page_id: str, principal: PrincipalDep, services: ServicesDep
) -> list[PageSummary]:
    return services.pages.backlinks(principal, page_id)


# ------------------------------------------------------------------ versions


@router.get("/pages/{page_id}/versions", response_model=list[VersionView])
def list_versions(
    page_id: str, principal: PrincipalDep, services: ServicesDep
) -> list[VersionView]:
    return services.versions.history(principal, page_id)


@router.get("/pages/{page_id}/versions/{version}", response_model=VersionDetail)
def get_version(
    page_id: str, version: int, principal: PrincipalDep, services: ServicesDep
) -> VersionDetail:
    return services.versions.get(principal, page_id, version)


@router.post("/pages/{page_id}/versions/{version}/restore", response_model=PageDetail)
def restore_version(
    page_id: str, version: int, body: RestoreBody, principal: PrincipalDep, services: ServicesDep
) -> PageDetail:
    return services.versions.restore(principal, page_id, version, body.message)


# ------------------------------------------------------------------ drafts and publish


@router.get("/pages/{page_id}/draft", response_model=DraftView | None)
def get_draft(page_id: str, principal: PrincipalDep, services: ServicesDep) -> DraftView | None:
    return services.drafts.get(principal, page_id)


@router.get("/pages/{page_id}/drafts", response_model=list[DraftView])
def list_drafts(page_id: str, principal: PrincipalDep, services: ServicesDep) -> list[DraftView]:
    return services.drafts.list_drafts(principal, page_id)


@router.put("/pages/{page_id}/draft", response_model=DraftView)
def save_draft(
    page_id: str, body: DraftPut, principal: PrincipalDep, services: ServicesDep
) -> DraftView:
    return services.drafts.save(
        principal, page_id, body.title, body.markdown, body.base_version, body.message
    )


@router.delete("/pages/{page_id}/draft", status_code=204)
def discard_draft(
    page_id: str, principal: PrincipalDep, services: ServicesDep, owner: str | None = None
) -> None:
    services.drafts.discard(principal, page_id, owner)


@router.post("/pages/{page_id}/publish", response_model=PageDetail)
def publish_draft(
    page_id: str, body: PublishBody, principal: PrincipalDep, services: ServicesDep
) -> PageDetail:
    return services.drafts.publish(principal, page_id, body.message, body.owner)


# ------------------------------------------------------------------ editing lock


@router.post("/pages/{page_id}/lock", response_model=LockStatus)
def heartbeat_lock(page_id: str, principal: PrincipalDep, services: ServicesDep) -> LockStatus:
    return services.locks.heartbeat(principal, page_id)


@router.get("/pages/{page_id}/lock", response_model=LockStatus)
def get_lock(page_id: str, principal: PrincipalDep, services: ServicesDep) -> LockStatus:
    return services.locks.status(principal, page_id)


@router.delete("/pages/{page_id}/lock", status_code=204)
def release_lock(page_id: str, principal: PrincipalDep, services: ServicesDep) -> None:
    services.locks.release(principal, page_id)


# ------------------------------------------------------------------ labels


@router.get("/labels", response_model=list[LabelCount])
def list_labels(principal: PrincipalDep, services: ServicesDep) -> list[LabelCount]:
    return services.labels.labels(principal)


@router.get("/labels/{label}/pages", response_model=list[PageSummary])
def list_label_pages(
    label: str, principal: PrincipalDep, services: ServicesDep
) -> list[PageSummary]:
    return services.labels.pages(principal, label)
