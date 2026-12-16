"""Small OIDC resource-server validator for Keycloak-issued bearer tokens."""

from __future__ import annotations

import time
from typing import Any

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

from app.core.config import Settings
from app.core.errors import DomainError, unauthorized

_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}


async def _jwks(url: str) -> dict[str, Any]:
    cached = _jwks_cache.get(url)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            value = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise unauthorized("Identity provider keys are unavailable") from exc
    if not isinstance(value, dict) or not isinstance(value.get("keys"), list):
        raise unauthorized("Identity provider keys are invalid")
    _jwks_cache[url] = (time.monotonic() + 300, value)
    return value


async def validate_oidc_token(token: str, *, issuer: str, audience: str, jwks_url: str) -> dict[str, Any]:
    if not token:
        raise unauthorized("Missing bearer token")
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if not kid or header.get("alg") != "RS256":
            raise unauthorized("Invalid identity token")
        keys = (await _jwks(jwks_url)).get("keys", [])
        jwk = next((key for key in keys if key.get("kid") == kid), None)
        if jwk is None:
            _jwks_cache.pop(jwks_url, None)
            keys = (await _jwks(jwks_url)).get("keys", [])
            jwk = next((key for key in keys if key.get("kid") == kid), None)
        if jwk is None:
            raise unauthorized("Invalid identity token")
        key = RSAAlgorithm.from_jwk(jwk)
        claims = jwt.decode(
            token,
            key=key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["iss", "sub", "aud", "exp"]},
        )
    except DomainError:
        raise
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise unauthorized("Invalid identity token") from exc
    if not claims.get("sub") or claims.get("iss") != issuer:
        raise unauthorized("Invalid identity token")
    return claims


async def validate_staff_token(token: str, settings: Settings) -> dict[str, Any]:
    return await validate_oidc_token(
        token,
        issuer=settings.KEYCLOAK_STAFF_ISSUER,
        audience=settings.KEYCLOAK_STAFF_AUDIENCE,
        jwks_url=settings.KEYCLOAK_STAFF_JWKS_URL,
    )


async def validate_bidder_token(token: str, settings: Settings) -> dict[str, Any]:
    return await validate_oidc_token(
        token,
        issuer=settings.KEYCLOAK_BIDDER_ISSUER,
        audience=settings.KEYCLOAK_BIDDER_AUDIENCE,
        jwks_url=settings.KEYCLOAK_BIDDER_JWKS_URL,
    )
