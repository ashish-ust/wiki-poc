"""Request bodies. Response models live in app/core/views.py."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.models import Message, Role, Scope


class LoginBody(BaseModel):
    email: str
    password: str


class SpaceCreate(BaseModel):
    key: str = Field(examples=["PROJ"])
    name: str
    description: str = ""


class SpaceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    agent_edits_require_review: bool | None = None
    default_model: str | None = None
    archived: bool | None = None


class MemberPut(BaseModel):
    email: str
    role: Role


class TemplatePut(BaseModel):
    markdown: str


class PageCreate(BaseModel):
    space_key: str
    title: str
    markdown: str = ""
    parent_id: str | None = None
    labels: list[str] | None = None
    message: str = ""


class PageUpdate(BaseModel):
    markdown: str
    base_version: int
    mode: Literal["replace", "append", "section"] = "replace"
    section_heading: str | None = None
    message: str = ""
    title: str | None = None


class PageMove(BaseModel):
    parent_id: str | None = None
    before_id: str | None = None
    after_id: str | None = None


class PageCopy(BaseModel):
    target_space_key: str | None = None
    parent_id: str | None = None
    title: str | None = None


class LabelsPut(BaseModel):
    labels: list[str]


class RestoreBody(BaseModel):
    message: str = ""


class DraftPut(BaseModel):
    title: str
    markdown: str
    base_version: int
    message: str = ""


class PublishBody(BaseModel):
    message: str = ""
    owner: str | None = Field(
        default=None, description="Publish another owner's draft (agent review)"
    )


class PresignBody(BaseModel):
    name: str
    content_type: str | None = None
    size: int = Field(ge=0)


class DiagramPut(BaseModel):
    xml: str
    svg: str | None = None
    message: str = ""


class CommentCreate(BaseModel):
    text: str
    anchor_text: str | None = None


class CommentPatch(BaseModel):
    resolved: bool


class AskBody(BaseModel):
    question: str
    spaces: list[str] | None = None
    model: str | None = None
    history: list[Message] = Field(default_factory=list, max_length=12)


class TokenCreate(BaseModel):
    name: str
    scopes: list[Scope] = Field(default_factory=lambda: [Scope.READ])
    spaces: list[str] | None = None
    expires_in_days: int | None = Field(default=90, ge=1, le=3650)


class UserCreate(BaseModel):
    email: str
    name: str
    password: str | None = None
    is_admin: bool = False


class ImportResult(BaseModel):
    created: int
    skipped: list[str]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    runtime: str
    version: str


class ClientConfig(BaseModel):
    auth: Literal["local", "cognito"]
    models: list[str]
    default_model: str
    max_attachment_mb: int
    cognito_domain: str | None = None
    cognito_client_id: str | None = None
