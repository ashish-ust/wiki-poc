"""The service container: every use case, built from ports. The UI, REST, MCP, scripts and
Lambda handlers all go through this one object (principle 6)."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.attachments import AttachmentService, CommentService
from app.core.base import Deps
from app.core.identity import Authenticator, TokenService, UserService
from app.core.indexing import IndexingService
from app.core.pages import PageService
from app.core.portability import LabelService, PortabilityService
from app.core.search import AskService, SearchService
from app.core.spaces import SpaceService
from app.core.versions import DraftService, LockService, VersionService
from app.ports import Auth


@dataclass
class Services:
    deps: Deps
    spaces: SpaceService
    pages: PageService
    versions: VersionService
    drafts: DraftService
    locks: LockService
    attachments: AttachmentService
    comments: CommentService
    search: SearchService
    ask: AskService
    users: UserService
    tokens: TokenService
    auth: Authenticator
    indexing: IndexingService
    labels: LabelService
    portability: PortabilityService


def build_services(deps: Deps, auth: Auth) -> Services:
    pages = PageService(deps)
    search = SearchService(deps)
    tokens = TokenService(deps)
    return Services(
        deps=deps,
        spaces=SpaceService(deps),
        pages=pages,
        versions=VersionService(deps, pages),
        drafts=DraftService(deps, pages),
        locks=LockService(deps),
        attachments=AttachmentService(deps),
        comments=CommentService(deps),
        search=search,
        ask=AskService(deps, search),
        users=UserService(deps),
        tokens=tokens,
        auth=Authenticator(deps, auth, tokens),
        indexing=IndexingService(deps),
        labels=LabelService(deps),
        portability=PortabilityService(deps, pages),
    )
