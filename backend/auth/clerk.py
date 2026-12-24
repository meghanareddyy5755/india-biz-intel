import json
import re
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db.session import get_db
from backend.services.credits import ensure_workspace_and_monthly_credits

_SLUG_SAFE_RE = re.compile(r"[^a-z0-9\-_]+")


def _sanitize_slug(raw: str) -> str:
    s = _SLUG_SAFE_RE.sub("-", raw.strip().lower()).strip("-_")
    return s[:64] or "default-dev"


@dataclass(slots=True)
class AuthContext:
    user_id: str
    email: str | None
    workspace_id: int
    workspace_slug: str
    workspace_name: str
    plan_tier: str
    monthly_credit_allowance: int
    role: str
    auth_mode: str


class ClerkJWTVerifier:
    """Verifies Clerk RS256 session JWTs via JWKS URL (or injected key/JWKS for tests)."""

    def __init__(
        self,
        *,
        jwks_url: str = "",
        issuer: str = "",
        audience: str = "",
        jwks_data: dict[str, Any] | None = None,
    ) -> None:
        self.jwks_url = jwks_url.strip()
        self.issuer = issuer.strip()
        self.audience = audience.strip()
        self._jwks_data = jwks_data
        self._jwk_client: jwt.PyJWKClient | None = (
            jwt.PyJWKClient(self.jwks_url) if self.jwks_url and not jwks_data else None
        )

    def _get_signing_key(self, token: str) -> Any:
        if self._jwks_data is not None:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            keys = self._jwks_data.get("keys") or []
            matched = next((k for k in keys if not kid or k.get("kid") == kid), None)
            if matched is None:
                raise jwt.InvalidKeyError("No matching JWK found for token kid")
            return jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(matched))

        if self._jwk_client is None:
            raise RuntimeError("CLERK_JWKS_URL is not configured for AUTH_MODE=clerk")
        return self._jwk_client.get_signing_key_from_jwt(token).key

    def verify(self, token: str) -> dict[str, Any]:
        signing_key = self._get_signing_key(token)
        options = {
            "verify_aud": bool(self.audience),
            "verify_iss": bool(self.issuer),
            "require": ["exp", "sub"],
        }
        return jwt.decode(
            token,
            signing_key,
            algorithms=["RS256"],
            audience=self.audience or None,
            issuer=self.issuer or None,
            options=options,
        )


_cached_verifier: ClerkJWTVerifier | None = None
_cached_verifier_cfg: tuple[str, str, str] | None = None


def get_clerk_verifier() -> ClerkJWTVerifier:
    global _cached_verifier, _cached_verifier_cfg
    settings = get_settings()
    cfg = (settings.clerk_jwks_url, settings.clerk_issuer, settings.clerk_audience)
    if _cached_verifier is None or _cached_verifier_cfg != cfg:
        _cached_verifier = ClerkJWTVerifier(
            jwks_url=settings.clerk_jwks_url,
            issuer=settings.clerk_issuer,
            audience=settings.clerk_audience,
        )
        _cached_verifier_cfg = cfg
    return _cached_verifier


def get_current_auth(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_dev_user_id: str | None = Header(default=None, alias="X-Dev-User-Id"),
    x_workspace_slug: str | None = Header(default=None, alias="X-Workspace-Slug"),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated user + workspace under AUTH_MODE=dev_bypass|clerk."""
    settings = get_settings()

    if settings.auth_mode == "dev_bypass":
        user_id = (x_dev_user_id or "dev_user_local").strip() or "dev_user_local"
        ws_slug = _sanitize_slug(x_workspace_slug or "default-dev")
        ws_name = (
            "Default Dev Workspace"
            if ws_slug == "default-dev"
            else ws_slug.replace("-", " ").title()
        )
        ws = ensure_workspace_and_monthly_credits(
            db,
            slug=ws_slug,
            name=ws_name,
            clerk_user_id=user_id,
            email=f"{user_id}@local.dev",
            role="owner",
        )
        return AuthContext(
            user_id=user_id,
            email=f"{user_id}@local.dev",
            workspace_id=int(ws.id),
            workspace_slug=ws.slug,
            workspace_name=ws.name,
            plan_tier=ws.plan_tier,
            monthly_credit_allowance=int(ws.monthly_credit_allowance),
            role="owner",
            auth_mode="dev_bypass",
        )

    # AUTH_MODE == "clerk": strictly verify RS256 JWT
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token (AUTH_MODE=clerk)",
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token",
        )

    verifier = get_clerk_verifier()
    try:
        claims = verifier.verify(token)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {exc}",
        ) from exc

    user_id = str(claims["sub"])
    email = str(claims["email"]) if claims.get("email") else None
    org_id = str(claims["org_id"]) if claims.get("org_id") else None
    org_slug = str(claims["org_slug"]) if claims.get("org_slug") else None
    org_role = str(claims.get("org_role") or "owner").removeprefix("org:")

    if org_id:
        ws_slug = _sanitize_slug(org_slug or org_id)
        ws_name = org_slug.replace("-", " ").title() if org_slug else f"Org {org_id[:10]}"
    else:
        ws_slug = _sanitize_slug(f"user-{user_id}")
        ws_name = email or f"Personal ({user_id[:10]})"

    ws = ensure_workspace_and_monthly_credits(
        db,
        slug=ws_slug,
        name=ws_name,
        clerk_org_id=org_id,
        clerk_user_id=user_id,
        email=email,
        role=org_role if org_role in ("owner", "admin", "member") else "member",
    )
    return AuthContext(
        user_id=user_id,
        email=email,
        workspace_id=int(ws.id),
        workspace_slug=ws.slug,
        workspace_name=ws.name,
        plan_tier=ws.plan_tier,
        monthly_credit_allowance=int(ws.monthly_credit_allowance),
        role=org_role if org_role in ("owner", "admin", "member") else "member",
        auth_mode="clerk",
    )
