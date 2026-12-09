"""Spaces: create, rename, archive, members, templates (F1, F12)."""

from __future__ import annotations

from app.core.acl import Acl
from app.core.base import ServiceBase, content_key
from app.core.errors import AlreadyExistsError, NotFoundError, ValidationError
from app.core.ids import SPACE_KEY_RE, new_id
from app.core.models import (
    Member,
    Page,
    PageVersion,
    Principal,
    PrincipalKind,
    Role,
    Scope,
    Space,
    Template,
)
from app.core.ordering import first
from app.core.views import MemberView, SpaceView, TemplateView


def space_view(space: Space, role: Role) -> SpaceView:
    return SpaceView(
        id=space.id,
        key=space.key,
        name=space.name,
        description=space.description,
        home_page_id=space.home_page_id,
        archived=space.archived,
        agent_edits_require_review=space.agent_edits_require_review,
        default_model=space.default_model,
        role=role,
    )


class SpaceService(ServiceBase):
    def list_spaces(
        self, principal: Principal, *, include_archived: bool = True
    ) -> list[SpaceView]:
        Acl.require_scope(principal, Scope.READ)
        views = []
        for space in sorted(self.store.list_spaces(), key=lambda s: s.name.lower()):
            role = self._role(principal, space)
            if role is not None and (include_archived or not space.archived):
                views.append(space_view(space, role))
        return views

    def get(self, principal: Principal, key: str) -> SpaceView:
        space = self._space_by_key(key)
        return space_view(space, self._require(principal, space, Role.VIEWER))

    def create(self, principal: Principal, key: str, name: str, description: str = "") -> SpaceView:
        Acl.require_scope(principal, Scope.WRITE)
        if principal.kind is PrincipalKind.AGENT:
            raise ValidationError("agents cannot create spaces")
        key = key.strip().upper()
        if not SPACE_KEY_RE.match(key):
            raise ValidationError(
                "space key must be 2-16 characters, A-Z and 0-9, starting with a letter"
            )
        if not name.strip():
            raise ValidationError("space name is required")
        if self.store.get_space_by_key(key):
            raise AlreadyExistsError(f"space {key} already exists")
        now = self.clock.now()
        space = Space(
            id=new_id(),
            key=key,
            name=name.strip(),
            description=description,
            created_at=now,
            created_by=principal.user_id,
        )
        self.store.create_space(space)
        self.store.put_member(Member(space_id=space.id, user_id=principal.user_id, role=Role.ADMIN))
        space.home_page_id = self._create_home(space, principal)
        self.store.update_space(space)
        return space_view(space, Role.ADMIN)

    def _create_home(self, space: Space, principal: Principal) -> str:
        now = self.clock.now()
        page = Page(
            id=new_id(),
            space_id=space.id,
            title=space.name,
            position=first(),
            created_at=now,
            created_by=principal.actor,
            updated_at=now,
            updated_by=principal.actor,
        )
        # The page title already shows the space name, so the body starts without a heading.
        body = f"{space.description or 'Welcome to this space.'}\n\n::toc\n"
        blob = self.deps.blobs.put(content_key(space.id, page.id), body.encode(), "text/markdown")
        version = PageVersion(
            page_id=page.id,
            version=1,
            title=page.title,
            author=principal.actor,
            message="Space created",
            created_at=now,
            blob_ref=blob.ref,
        )
        self.store.create_page(page, version)
        return page.id

    def update(
        self,
        principal: Principal,
        key: str,
        *,
        name: str | None = None,
        description: str | None = None,
        agent_edits_require_review: bool | None = None,
        default_model: str | None = None,
        archived: bool | None = None,
    ) -> SpaceView:
        space = self._space_by_key(key)
        member = self.store.get_member(space.id, principal.user_id)
        role = Acl.role_in(principal, space, member)
        if role is None:
            raise NotFoundError("space not found")
        if role is not Role.ADMIN:
            Acl.require(principal, space, member, Role.ADMIN)
        if name is not None:
            if not name.strip():
                raise ValidationError("space name is required")
            space.name = name.strip()
        if description is not None:
            space.description = description
        if agent_edits_require_review is not None:
            space.agent_edits_require_review = agent_edits_require_review
        if default_model is not None:
            if default_model and default_model not in self.settings.allowed_models:
                raise ValidationError(f"unknown model {default_model!r}")
            space.default_model = default_model or None
        if archived is not None:
            space.archived = archived
        self.store.update_space(space)
        return space_view(space, Role.ADMIN)

    # ---------------------------------------------------------------- members

    def members(self, principal: Principal, key: str) -> list[MemberView]:
        space = self._space_by_key(key)
        self._require(principal, space, Role.VIEWER)
        views = []
        for m in self.store.list_members(space.id):
            user = self.store.get_user(m.user_id)
            views.append(
                MemberView(
                    user_id=m.user_id,
                    email=user.email if user else "",
                    name=user.name if user else m.user_id,
                    role=m.role,
                )
            )
        return sorted(views, key=lambda v: (-v.role.rank, v.name.lower()))

    def set_member(self, principal: Principal, key: str, email: str, role: Role) -> MemberView:
        space = self._space_by_key(key)
        self._require_admin_even_if_archived(principal, space)
        user = self.store.get_user_by_email(email.strip().lower())
        if user is None:
            raise NotFoundError(f"no user with email {email}")
        current = self.store.get_member(space.id, user.id)
        if current and current.role is Role.ADMIN and role is not Role.ADMIN:
            self._ensure_other_admin(space.id, user.id)
        self.store.put_member(Member(space_id=space.id, user_id=user.id, role=role))
        return MemberView(user_id=user.id, email=user.email, name=user.name, role=role)

    def remove_member(self, principal: Principal, key: str, user_id: str) -> None:
        space = self._space_by_key(key)
        self._require_admin_even_if_archived(principal, space)
        current = self.store.get_member(space.id, user_id)
        if current is None:
            raise NotFoundError("member not found")
        if current.role is Role.ADMIN:
            self._ensure_other_admin(space.id, user_id)
        self.store.remove_member(space.id, user_id)

    def _ensure_other_admin(self, space_id: str, user_id: str) -> None:
        admins = [m for m in self.store.list_members(space_id) if m.role is Role.ADMIN]
        if all(m.user_id == user_id for m in admins):
            raise ValidationError("a space must keep at least one admin")

    def _require_admin_even_if_archived(self, principal: Principal, space: Space) -> None:
        role = self._role(principal, space)
        if role is None:
            raise NotFoundError("space not found")
        Acl.require_scope(principal, Scope.WRITE)
        if role is not Role.ADMIN:
            Acl.require(
                principal, space, self.store.get_member(space.id, principal.user_id), Role.ADMIN
            )

    # ---------------------------------------------------------------- templates

    def templates(self, principal: Principal, key: str) -> list[TemplateView]:
        space = self._space_by_key(key)
        self._require(principal, space, Role.VIEWER)
        items = sorted(self.store.list_templates(space.id), key=lambda t: t.name.lower())
        return [TemplateView(name=t.name, markdown=t.markdown) for t in items]

    def put_template(
        self, principal: Principal, key: str, name: str, markdown: str
    ) -> TemplateView:
        space = self._space_by_key(key)
        self._require(principal, space, Role.ADMIN)
        if not name.strip():
            raise ValidationError("template name is required")
        template = Template(
            space_id=space.id, name=name.strip(), markdown=markdown, created_at=self.clock.now()
        )
        self.store.put_template(template)
        return TemplateView(name=template.name, markdown=markdown)

    def delete_template(self, principal: Principal, key: str, name: str) -> None:
        space = self._space_by_key(key)
        self._require(principal, space, Role.ADMIN)
        self.store.delete_template(space.id, name)
