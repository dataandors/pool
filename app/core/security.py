"""Verification of Supabase Auth access tokens (JWTs).

Supabase Auth signs the tokens; this API only verifies them. Two setups:

* Asymmetric signing keys (current Supabase default): leave
  SUPABASE_JWT_SECRET empty and keys are fetched from the project's JWKS URL.
* Legacy shared secret: set SUPABASE_JWT_SECRET and tokens are checked with HS256.
"""

import uuid
from functools import lru_cache
from typing import Any

import jwt
from pydantic import BaseModel

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

_ASYMMETRIC_ALGORITHMS = ["RS256", "ES256", "EdDSA"]


class TokenPayload(BaseModel):
    sub: uuid.UUID
    email: str | None = None
    phone: str | None = None
    role: str | None = None
    session_id: uuid.UUID | None = None
    exp: int
    app_metadata: dict[str, Any] = {}
    user_metadata: dict[str, Any] = {}


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(settings.supabase_jwks_url, cache_keys=True, lifespan=600)


def decode_access_token(token: str) -> TokenPayload:
    options = {"require": ["exp", "sub"]}
    try:
        if settings.SUPABASE_JWT_SECRET:
            claims = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience=settings.SUPABASE_JWT_AUDIENCE,
                options=options,
            )
        else:
            signing_key = _jwks_client().get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=_ASYMMETRIC_ALGORITHMS,
                audience=settings.SUPABASE_JWT_AUDIENCE,
                issuer=settings.supabase_issuer,
                options=options,
            )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid access token", code="invalid_token") from exc
    return TokenPayload.model_validate(claims)
