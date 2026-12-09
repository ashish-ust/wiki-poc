"""Spaces, members, templates, page tree."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import PrincipalDep, ServicesDep
from app.api.schemas import MemberPut, SpaceCreate, SpaceUpdate, TemplatePut
from app.core.views import MemberView, SpaceView, TemplateView, TreeNode

router = APIRouter(prefix="/spaces", tags=["spaces"])


@router.get("", response_model=list[SpaceView])
def list_spaces(
    principal: PrincipalDep, services: ServicesDep, include_archived: bool = True
) -> list[SpaceView]:
    return services.spaces.list_spaces(principal, include_archived=include_archived)


@router.post("", response_model=SpaceView, status_code=201)
def create_space(body: SpaceCreate, principal: PrincipalDep, services: ServicesDep) -> SpaceView:
    return services.spaces.create(principal, body.key, body.name, body.description)


@router.get("/{key}", response_model=SpaceView)
def get_space(key: str, principal: PrincipalDep, services: ServicesDep) -> SpaceView:
    return services.spaces.get(principal, key)


@router.patch("/{key}", response_model=SpaceView)
def update_space(
    key: str, body: SpaceUpdate, principal: PrincipalDep, services: ServicesDep
) -> SpaceView:
    return services.spaces.update(principal, key, **body.model_dump(exclude_unset=True))


@router.get("/{key}/tree", response_model=list[TreeNode])
def get_page_tree(
    key: str,
    principal: PrincipalDep,
    services: ServicesDep,
    parent_id: str | None = None,
    depth: int = Query(1, ge=1, le=10),
) -> list[TreeNode]:
    return services.pages.tree(principal, key, parent_id, depth)


@router.get("/{key}/members", response_model=list[MemberView])
def list_members(key: str, principal: PrincipalDep, services: ServicesDep) -> list[MemberView]:
    return services.spaces.members(principal, key)


@router.put("/{key}/members", response_model=MemberView)
def put_member(
    key: str, body: MemberPut, principal: PrincipalDep, services: ServicesDep
) -> MemberView:
    return services.spaces.set_member(principal, key, body.email, body.role)


@router.delete("/{key}/members/{user_id}", status_code=204)
def remove_member(key: str, user_id: str, principal: PrincipalDep, services: ServicesDep) -> None:
    services.spaces.remove_member(principal, key, user_id)


@router.get("/{key}/templates", response_model=list[TemplateView])
def list_templates(key: str, principal: PrincipalDep, services: ServicesDep) -> list[TemplateView]:
    return services.spaces.templates(principal, key)


@router.put("/{key}/templates/{name}", response_model=TemplateView)
def put_template(
    key: str, name: str, body: TemplatePut, principal: PrincipalDep, services: ServicesDep
) -> TemplateView:
    return services.spaces.put_template(principal, key, name, body.markdown)


@router.delete("/{key}/templates/{name}", status_code=204)
def delete_template(key: str, name: str, principal: PrincipalDep, services: ServicesDep) -> None:
    services.spaces.delete_template(principal, key, name)
