"""Service results. These are also the REST response models and MCP tool results."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.models import Role, Scope


class SpaceView(BaseModel):
    id: str
    key: str
    name: str
    description: str
    home_page_id: str | None
    archived: bool
    agent_edits_require_review: bool
    default_model: str | None
    role: Role


class MemberView(BaseModel):
    user_id: str
    email: str
    name: str
    role: Role


class Crumb(BaseModel):
    id: str
    title: str


class PageSummary(BaseModel):
    id: str
    space_id: str
    space_key: str
    parent_id: str | None
    title: str
    version: int
    labels: list[str]
    updated_at: datetime
    updated_by: str


class PageDetail(PageSummary):
    markdown: str
    breadcrumbs: list[Crumb]
    created_at: datetime
    created_by: str
    viewing_version: int
    can_edit: bool
    status: Literal["published", "pending_review"] = "published"
    path: str = Field(description="SPACEKEY/Parent/Child")


class TreeNode(BaseModel):
    id: str
    title: str
    position: str
    has_children: bool
    children: list[TreeNode] | None = None


class VersionView(BaseModel):
    version: int
    title: str
    author: str
    message: str
    created_at: datetime
    restored_from: int | None


class VersionDetail(VersionView):
    page_id: str
    markdown: str


class DraftView(BaseModel):
    page_id: str
    owner: str
    title: str
    markdown: str
    base_version: int
    message: str
    updated_at: datetime


class LockStatus(BaseModel):
    page_id: str
    held_by_me: bool
    holder_id: str | None
    holder_name: str | None
    expires_at: datetime | None


class AttachmentView(BaseModel):
    page_id: str
    name: str
    size: int
    content_type: str
    version: int
    created_at: datetime
    created_by: str
    is_diagram: bool


class DiagramView(BaseModel):
    page_id: str
    filename: str
    version: int
    xml: str
    text: str
    pages: list[str]


class CommentView(BaseModel):
    id: str
    page_id: str
    author: str
    author_name: str
    text: str
    anchor_text: str | None
    resolved: bool
    created_at: datetime
    updated_at: datetime


class SearchResult(BaseModel):
    page_id: str
    space_id: str
    space_key: str
    title: str
    path: str
    anchor: str
    snippet: str
    score: float


class Citation(BaseModel):
    n: int
    page_id: str
    space_key: str
    title: str
    path: str
    anchor: str
    url: str


class AskResult(BaseModel):
    answer: str
    citations: list[Citation]
    model: str
    input_tokens: int
    output_tokens: int
    covered: bool = Field(description="False when the docs did not cover the question")
    prompt_version: str


class TokenView(BaseModel):
    id: str = Field(description="Opaque token id (hash prefix) used to revoke")
    name: str
    scopes: list[Scope]
    space_keys: list[str] | None
    expires_at: datetime | None
    created_at: datetime
    last_used_at: datetime | None
    prefix: str


class CreatedToken(TokenView):
    secret: str = Field(description="Shown once. Store it now; only its hash is kept.")


class UserView(BaseModel):
    id: str
    email: str
    name: str
    is_admin: bool


class TemplateView(BaseModel):
    name: str
    markdown: str


class LabelCount(BaseModel):
    label: str
    count: int


class UpdateResult(BaseModel):
    status: Literal["published", "pending_review"]
    page: PageDetail | None = None
    draft: DraftView | None = None
