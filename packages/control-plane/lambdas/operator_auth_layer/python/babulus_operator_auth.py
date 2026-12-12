"""Operator access-token verification for the Babulus router.

Operators sign in on the Studio (babul.us) Cognito user pool; the control plane
owns no pool. API Gateway's JWT authorizer turns away requests without a valid
Studio-pool token, and the router calls :func:`verify_operator_token` on every
operator route. It also covers the routes that carry no authorizer, because a
Batch worker's single-use job token is not a Cognito token.

A token passes only when its RS256 signature verifies against the user pool's
published JWKS, its issuer is exactly the configured user pool, it has not
expired, it is an access token, it was issued to one of the allowed app
clients, and its user is in the operators group. Missing configuration denies
every token.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any

import jwt

REQUIRED_CLAIMS = ["exp", "iat", "iss", "sub", "token_use", "client_id"]
CLOCK_SKEW_LEEWAY_SECONDS = 5
UNKNOWN_KEY_REFRESH_INTERVAL_SECONDS = 60

_jwk_clients: dict[str, jwt.PyJWKClient] = {}
_last_unknown_key_refresh: dict[str, float] = {}


class OperatorTokenError(Exception):
    """Raised when a bearer token is not a valid operator access token.

    :param reason: Short machine-readable reason for the rejection.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bearer_token(headers: dict[str, str]) -> str:
    """Return the bearer token from an ``Authorization`` header, or ``""``.

    :param headers: Request headers with any key casing.
    :returns: The token after ``Bearer``, stripped, or an empty string.
    """
    for key, value in (headers or {}).items():
        if key.lower() == "authorization":
            scheme, _, token = str(value).partition(" ")
            if scheme.lower() == "bearer":
                return token.strip()
            return ""
    return ""


def user_pool_issuer(user_pool_id: str) -> str:
    """Return the Cognito issuer URL for a user pool id.

    :param user_pool_id: Pool id such as ``us-east-1_AbCdEf``.
    :returns: ``https://cognito-idp.<region>.amazonaws.com/<pool id>``.
    """
    region = user_pool_id.split("_", 1)[0]
    return f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"


OPERATORS_GROUP = "operators"
_ACCOUNT_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE
)


def verify_access_token(token: str) -> dict[str, Any]:
    """Verify a Studio user pool access token and return its claims.

    Reads ``USER_POOL_ID`` (the Studio user pool) and ``ALLOWED_CLIENT_IDS``
    (comma-separated Studio app client ids) from the environment on every call.
    This proves who the caller is; it grants nothing. Callers decide what the
    token's groups allow: :func:`verify_operator_token` for operators,
    :func:`token_account_ids` for an Account's members.

    :param token: The raw JWT from the ``Authorization`` header.
    :returns: The verified token claims.
    :raises OperatorTokenError: If the token is missing, forged, expired,
        not an access token, issued to another client, or if the verifier is
        not configured.
    """
    user_pool_id = os.environ.get("USER_POOL_ID", "").strip()
    allowed_client_ids = {
        client_id.strip()
        for client_id in os.environ.get("ALLOWED_CLIENT_IDS", "").split(",")
        if client_id.strip()
    }
    if not user_pool_id or not allowed_client_ids:
        raise OperatorTokenError("verifier_not_configured")
    if not token:
        raise OperatorTokenError("missing_bearer")

    issuer = user_pool_issuer(user_pool_id)
    try:
        signing_key = _signing_key(issuer, token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            leeway=CLOCK_SKEW_LEEWAY_SECONDS,
            options={"require": REQUIRED_CLAIMS, "verify_aud": False},
        )
    except jwt.ExpiredSignatureError as exc:
        raise OperatorTokenError("token_expired") from exc
    except jwt.PyJWTError as exc:
        raise OperatorTokenError("invalid_token") from exc

    if claims.get("token_use") != "access":
        raise OperatorTokenError("not_an_access_token")
    if claims.get("client_id") not in allowed_client_ids:
        raise OperatorTokenError("client_not_allowed")
    return claims


def token_groups(claims: dict[str, Any]) -> list[str]:
    """Return the Cognito groups named in verified token claims.

    :param claims: Claims returned by :func:`verify_access_token`.
    :returns: The ``cognito:groups`` entries that are strings.
    """
    groups = claims.get("cognito:groups") or []
    return [group for group in groups if isinstance(group, str)]


def token_account_ids(claims: dict[str, Any]) -> list[str]:
    """Return the Prospectus Account ids a verified token's user belongs to.

    The Studio's sign-in service puts the person in one Cognito group per
    Account they may use Babulus in, named by the Account's UUID. The data
    layer's own authorization reads the same groups (``groupDefinedIn``), so
    this is the Studio's source of truth for membership.

    :param claims: Claims returned by :func:`verify_access_token`.
    :returns: Lower-case Account UUIDs, in token order.
    """
    return [group.lower() for group in token_groups(claims) if _ACCOUNT_ID.match(group)]


def verify_operator_token(token: str) -> dict[str, Any]:
    """Verify a Cognito operator access token and return its claims.

    :param token: The raw JWT from the ``Authorization`` header.
    :returns: The verified token claims.
    :raises OperatorTokenError: If the token fails
        :func:`verify_access_token`, or its user is outside the operators
        group.
    """
    claims = verify_access_token(token)
    # Any Google account can sign in to the pool, so a valid token alone does
    # not make an operator. Only a person with AWS access can add a user to
    # this group.
    if OPERATORS_GROUP not in token_groups(claims):
        raise OperatorTokenError("not_an_operator")
    return claims


def _signing_key(issuer: str, token: str) -> jwt.PyJWK:
    """Return the pool signing key named by a token's ``kid`` header.

    A ``kid`` missing from the cached JWKS triggers at most one forced JWKS
    refresh per issuer every ``UNKNOWN_KEY_REFRESH_INTERVAL_SECONDS``, so
    unauthenticated callers cannot make every request fetch the JWKS.

    :param issuer: The user pool issuer URL.
    :param token: The raw JWT.
    :returns: The matching signing key.
    :raises OperatorTokenError: If the ``kid`` is malformed, or unknown and a
        refresh already happened recently.
    :raises jwt.PyJWTError: If the header or JWKS cannot be read.
    """
    kid = jwt.get_unverified_header(token).get("kid")
    if not isinstance(kid, str) or not kid:
        raise OperatorTokenError("invalid_token")
    client = _jwk_client(issuer)
    known_kids = {key.key_id for key in client.get_signing_keys()}
    if kid not in known_kids:
        now = time.monotonic()
        last_refresh = _last_unknown_key_refresh.get(issuer)
        if (
            last_refresh is not None
            and now - last_refresh < UNKNOWN_KEY_REFRESH_INTERVAL_SECONDS
        ):
            raise OperatorTokenError("unknown_signing_key")
        _last_unknown_key_refresh[issuer] = now
    return client.get_signing_key(kid)


def _jwk_client(issuer: str) -> jwt.PyJWKClient:
    """Return the cached JWKS client for an issuer.

    :param issuer: The user pool issuer URL.
    :returns: A key-caching :class:`jwt.PyJWKClient` for that pool's JWKS.
    """
    client = _jwk_clients.get(issuer)
    if client is None:
        client = jwt.PyJWKClient(
            f"{issuer}/.well-known/jwks.json", cache_keys=True, timeout=5
        )
        _jwk_clients[issuer] = client
    return client
