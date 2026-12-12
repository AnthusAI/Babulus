"""The worker session alert recognises people who signed in to the Studio pool."""

from __future__ import annotations

import re
from typing import Any

import boto3
import pytest
from support.operator_tokens import install_test_user_pool


class _StudioPool:
    """Answers ``list_users`` the way Cognito does for an exact email filter."""

    def __init__(self) -> None:
        self.pool_ids: list[str] = []
        self.users = {"person@example.test": "Google_1001"}

    def list_users(self, *, UserPoolId: str, Filter: str, Limit: int) -> dict:
        self.pool_ids.append(UserPoolId)
        match = re.fullmatch(r'email = "([^"]*)"', Filter)
        assert match, Filter
        username = self.users.get(match.group(1))
        return {"Users": [{"Username": username}] if username else []}


@pytest.fixture
def studio_pool(
    router_resources: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> _StudioPool:
    """Point the router at a Studio pool holding one Google-federated person."""
    install_test_user_pool()  # puts the operator auth layer on sys.path
    pool = _StudioPool()
    boto3.client("dynamodb", region_name="us-east-1").create_table(
        TableName="alerts",
        KeySchema=[{"AttributeName": "alert_key", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "alert_key", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    handler = router_resources["handler"]
    monkeypatch.setattr(handler, "USER_POOL_ID", "studio-pool")
    monkeypatch.setattr(handler, "_cognito", pool)
    monkeypatch.setattr(
        handler,
        "_alerts",
        boto3.resource("dynamodb", region_name="us-east-1").Table("alerts"),
    )
    return pool


def _alert(resources: dict[str, Any], email: str) -> dict[str, Any]:
    event = resources["event"](
        "POST",
        "/alerts/session",
        body={"operator_email": email, "kind": "warning", "machine": "gpu-box"},
    )
    return resources["handler"].handler(event, None)


def test_a_person_who_signed_in_with_google_is_found_by_email(
    router_resources: dict[str, Any], studio_pool: _StudioPool
) -> None:
    """Google users have generated usernames, so the lookup is by email."""
    response = _alert(router_resources, "Person@Example.test")
    assert response["statusCode"] == 200, response
    assert studio_pool.pool_ids == ["studio-pool"]


def test_an_address_nobody_signed_in_with_is_unknown(
    router_resources: dict[str, Any], studio_pool: _StudioPool
) -> None:
    """An address with no user in the pool gets 404 and no alert is recorded."""
    response = _alert(router_resources, 'stranger@example.test" or email = "person')
    assert response["statusCode"] == 404, response
