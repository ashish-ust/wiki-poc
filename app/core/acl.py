"""Authorization rules. Called from services (never only from routes)."""

from __future__ import annotations

from collections.abc import Iterable

from app.core.errors import ForbiddenError, NotFoundError
from app.core.models import Member, Principal, Role, Scope, Space


class Acl:
    """Pure decision logic. Membership data is passed in by the services."""

    @staticmethod
    def role_in(principal: Principal, space: Space, member: Member | None) -> Role | None:
        if principal.spaces is not None and space.id not in principal.spaces:
            return None
        if principal.is_admin and principal.scopes >= {Scope.READ}:
            role: Role | None = Role.ADMIN
        else:
            role = member.role if member else None
        if role is None:
            return None
        # Token scopes cap the role: a read-only token is a viewer everywhere.
        if Scope.WRITE not in principal.scopes and role.rank > Role.VIEWER.rank:
            role = Role.VIEWER
        return role

    @classmethod
    def require(
        cls, principal: Principal, space: Space, member: Member | None, needed: Role
    ) -> Role:
        role = cls.role_in(principal, space, member)
        if role is None:
            # Do not reveal that the space exists.
            raise NotFoundError("space not found")
        if role.rank < needed.rank:
            raise ForbiddenError(f"requires {needed.value} role in space {space.key}")
        if needed.rank >= Role.EDITOR.rank and space.archived:
            raise ForbiddenError(f"space {space.key} is archived (read-only)")
        return role

    @staticmethod
    def readable_space_ids(
        principal: Principal, spaces: Iterable[Space], memberships: Iterable[Member]
    ) -> list[str]:
        member_ids = {m.space_id for m in memberships}
        result: list[str] = []
        for space in spaces:
            if principal.spaces is not None and space.id not in principal.spaces:
                continue
            if principal.is_admin or space.id in member_ids:
                result.append(space.id)
        return result

    @staticmethod
    def require_scope(principal: Principal, scope: Scope) -> None:
        if scope not in principal.scopes:
            raise ForbiddenError(f"token lacks the '{scope.value}' scope")

    @staticmethod
    def require_admin(principal: Principal) -> None:
        if not principal.is_admin or Scope.WRITE not in principal.scopes:
            raise ForbiddenError("instance admin required")
