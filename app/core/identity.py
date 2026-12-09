"""Users, personal access tokens (F14), request authentication and rate limits."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta

from app.core.acl import Acl
from app.core.base import Deps, ServiceBase
from app.core.errors import (
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    UnauthorizedError,
    ValidationError,
)
from app.core.ids import PAT_PREFIX, new_id, new_pat_secret, sha256_hex
from app.core.models import Principal, PrincipalKind, Scope, Token, User
from app.core.views import CreatedToken, TokenView, UserView
from app.ports import Auth, Credentials

TOKEN_ID_LEN = 16
LAST_USED_GRANULARITY = timedelta(hours=1)


def user_view(user: User) -> UserView:
    return UserView(id=user.id, email=user.email, name=user.name, is_admin=user.is_admin)


class UserService(ServiceBase):
    def ensure(self, user_id: str, email: str, name: str) -> User:
        """Create or refresh a user record (just-in-time provisioning from Cognito)."""
        email = email.strip().lower()
        user = self.store.get_user(user_id)
        is_admin = email in self.settings.admin_emails
        if user is None:
            user = User(
                id=user_id,
                email=email,
                name=name or email,
                is_admin=is_admin,
                created_at=self.clock.now(),
            )
            self.store.put_user(user)
        elif is_admin and not user.is_admin:
            user.is_admin = True
            self.store.put_user(user)
        return user

    def create(
        self, email: str, name: str, *, is_admin: bool = False, user_id: str | None = None
    ) -> User:
        email = email.strip().lower()
        if "@" not in email:
            raise ValidationError("a valid email is required")
        if self.store.get_user_by_email(email):
            raise ValidationError(f"user {email} already exists")
        user = User(
            id=user_id or new_id(),
            email=email,
            name=name.strip() or email,
            is_admin=is_admin or email in self.settings.admin_emails,
            created_at=self.clock.now(),
        )
        self.store.put_user(user)
        return user

    def list_users(self, principal: Principal) -> list[UserView]:
        Acl.require_scope(principal, Scope.READ)
        return [user_view(u) for u in sorted(self.store.list_users(), key=lambda u: u.email)]

    def me(self, principal: Principal) -> UserView:
        user = self.store.get_user(principal.user_id)
        if user is None:
            raise NotFoundError("user not found")
        return user_view(user)


def token_view(token: Token, space_keys: list[str] | None) -> TokenView:
    return TokenView(
        id=token.token_hash[:TOKEN_ID_LEN],
        name=token.name,
        scopes=sorted(token.scopes),
        space_keys=space_keys,
        expires_at=token.expires_at,
        created_at=token.created_at,
        last_used_at=token.last_used_at,
        prefix=token.prefix,
    )


class TokenService(ServiceBase):
    def create(
        self,
        principal: Principal,
        name: str,
        scopes: Iterable[Scope],
        *,
        space_keys: list[str] | None = None,
        expires_in_days: int | None = 90,
    ) -> CreatedToken:
        if principal.kind is not PrincipalKind.USER:
            raise ForbiddenError("tokens can only be created by signed-in users")
        name = name.strip()
        if not name or len(name) > 64:
            raise ValidationError("token name must be 1-64 characters")
        scope_set = frozenset(scopes) or frozenset({Scope.READ})
        if any(t.name == name for t in self.store.list_tokens(principal.user_id)):
            raise ValidationError(f"you already have a token named {name!r}")
        space_ids = None
        if space_keys:
            space_ids = frozenset(self._space_by_key(k).id for k in space_keys)
        secret = new_pat_secret()
        now = self.clock.now()
        token = Token(
            token_hash=sha256_hex(secret),
            user_id=principal.user_id,
            name=name,
            scopes=scope_set,
            spaces=space_ids,
            created_at=now,
            prefix=secret[: len(PAT_PREFIX) + 4],
            expires_at=now + timedelta(days=expires_in_days) if expires_in_days else None,
        )
        self.store.put_token(token)
        view = token_view(token, self._keys(token))
        return CreatedToken(**view.model_dump(), secret=secret)

    def list_tokens(self, principal: Principal) -> list[TokenView]:
        tokens = sorted(
            self.store.list_tokens(principal.user_id), key=lambda t: t.created_at, reverse=True
        )
        return [token_view(t, self._keys(t)) for t in tokens]

    def revoke(self, principal: Principal, token_id: str) -> None:
        for token in self.store.list_tokens(principal.user_id):
            if token.token_hash.startswith(token_id) and len(token_id) >= TOKEN_ID_LEN:
                self.store.delete_token(principal.user_id, token.token_hash)
                return
        raise NotFoundError("token not found")

    def _keys(self, token: Token) -> list[str] | None:
        if token.spaces is None:
            return None
        return sorted(s.key for s in (self.store.get_space(i) for i in token.spaces) if s)

    def verify(self, secret: str) -> Principal | None:
        if not secret.startswith(PAT_PREFIX):
            return None
        token = self.store.get_token(sha256_hex(secret))
        now = self.clock.now()
        if token is None or (token.expires_at and token.expires_at <= now):
            return None
        user = self.store.get_user(token.user_id)
        if user is None:
            return None
        if token.last_used_at is None or now - token.last_used_at > LAST_USED_GRANULARITY:
            token.last_used_at = now
            self.store.put_token(token)
        return Principal(
            user_id=user.id,
            kind=PrincipalKind.AGENT,
            scopes=token.scopes,
            spaces=token.spaces,
            is_admin=user.is_admin,
            display_name=f"{user.name} ({token.name})",
            token_name=token.name,
        )


class Authenticator(ServiceBase):
    """Resolves request credentials: PATs here, user sessions/JWTs via the Auth port."""

    def __init__(self, deps: Deps, auth: Auth, tokens: TokenService) -> None:
        super().__init__(deps)
        self.auth = auth
        self.tokens = tokens

    def authenticate(self, credentials: Credentials) -> Principal:
        principal = self.try_authenticate(credentials)
        if principal is None:
            raise UnauthorizedError("authentication required")
        self._rate_limit(principal)
        return principal

    def try_authenticate(self, credentials: Credentials) -> Principal | None:
        header = credentials.authorization or ""
        if header.lower().startswith("bearer ") and header[7:].strip().startswith(PAT_PREFIX):
            return self.tokens.verify(header[7:].strip())
        return self.auth.verify(credentials)

    def _rate_limit(self, principal: Principal) -> None:
        limit = self.settings.rate_limit_per_minute
        if limit <= 0:
            return
        minute = self.clock.now().strftime("%Y%m%d%H%M")
        count = self.store.incr_counter(f"rl:{principal.user_id}:{minute}", ttl_seconds=120)
        if count > limit:
            raise RateLimitedError("too many requests; slow down")
