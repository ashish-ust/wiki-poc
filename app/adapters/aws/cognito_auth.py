"""Auth port on Amazon Cognito.

The API Gateway Lambda authorizer (``app/lambda_authorizer.py``) verifies the JWT against the
user pool's JWKS and passes the identity in its context; the API Lambda trusts that context
(it is set by API Gateway, never by the client). If the context is absent (tests, or a route
without the authorizer) the JWT is verified here instead.

The SPA sends the Cognito **ID token** (``Authorization: Bearer <id_token>``): it carries the
email used for just-in-time provisioning. Access tokens are accepted for users that already
exist.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import jwt
import structlog

from app.core.ids import PAT_PREFIX
from app.core.models import Principal, PrincipalKind, Scope, User
from app.ports import Credentials, Store

log = structlog.get_logger(__name__)

EnsureUser = Callable[[str, str, str], User]


class JwtVerifier:
    """Verifies Cognito ID/access tokens (RS256, issuer, audience/client_id, token_use, exp)."""

    def __init__(
        self,
        region: str,
        user_pool_id: str,
        client_id: str,
        jwks_client: jwt.PyJWKClient | None = None,
    ) -> None:
        self.issuer = f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"
        self.client_id = client_id
        self.jwks = jwks_client or jwt.PyJWKClient(
            f"{self.issuer}/.well-known/jwks.json", cache_keys=True, lifespan=3600
        )

    def verify(self, token: str) -> dict[str, Any] | None:
        try:
            key = self.jwks.get_signing_key_from_jwt(token).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self.issuer,
                options={"verify_aud": False, "require": ["exp", "iat", "sub", "token_use"]},
                leeway=30,
            )
        except (jwt.PyJWTError, ValueError) as exc:
            log.info("auth.jwt_rejected", reason=type(exc).__name__)
            return None
        use = claims.get("token_use")
        if use == "id" and claims.get("aud") == self.client_id:
            return claims
        if use == "access" and claims.get("client_id") == self.client_id:
            return claims
        log.info("auth.jwt_rejected", reason="audience")
        return None


def bearer(credentials: Credentials) -> str | None:
    header = credentials.authorization or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return None


class CognitoAuth:
    def __init__(self, store: Store, verifier: JwtVerifier | None) -> None:
        self.store = store
        self.verifier = verifier
        self._ensure: EnsureUser | None = None

    def bind(self, ensure: EnsureUser) -> None:
        """Set the JIT provisioning callback (``UserService.ensure``) once services exist."""
        self._ensure = ensure

    def _identity(self, credentials: Credentials) -> Mapping[str, str] | None:
        ctx = credentials.authorizer_context
        if ctx and ctx.get("kind") == PrincipalKind.USER.value and ctx.get("user_id"):
            return ctx
        token = bearer(credentials)
        if token is None or token.startswith(PAT_PREFIX) or self.verifier is None:
            return None
        claims = self.verifier.verify(token)
        if claims is None:
            return None
        return identity_context(claims)

    def verify(self, credentials: Credentials) -> Principal | None:
        ident = self._identity(credentials)
        if ident is None:
            return None
        user_id, email, name = ident["user_id"], ident.get("email", ""), ident.get("name", "")
        user: User | None
        if email and self._ensure is not None:
            user = self._ensure(user_id, email, name)
        else:
            user = self.store.get_user(user_id)
        if user is None:
            return None
        return Principal(
            user_id=user.id,
            kind=PrincipalKind.USER,
            scopes=frozenset({Scope.READ, Scope.WRITE}),
            is_admin=user.is_admin,
            display_name=user.name,
        )


def identity_context(claims: Mapping[str, Any]) -> dict[str, str]:
    """The authorizer context for a verified user JWT (all values are strings)."""
    email = str(claims.get("email") or "")
    return {
        "kind": PrincipalKind.USER.value,
        "user_id": str(claims["sub"]),
        "email": email,
        "name": str(claims.get("name") or claims.get("cognito:username") or email),
    }
