"""Steps for sites owned by an organization and managed by its members."""

from __future__ import annotations

import json
import uuid

from behave import given, then, when
from support.operator_tokens import operator_access_token, operator_headers
from support.router_harness import start_router

DEFAULT_VOICE = "af_heart"


def _org(name: str) -> str:
    """Return a stable Account UUID for an org name, so no UUID is in a spec."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{name}.orgs.invalid"))


def _router(context):
    if not hasattr(context, "cloud_router"):
        context.cloud_router = start_router(context)
    return context.cloud_router


def _headers(context, person: str) -> dict[str, str]:
    groups = tuple(_org(org) for org in context.memberships.get(person, []))
    return {"authorization": f"Bearer {operator_access_token(groups=groups)}"}


def _site_id(name: str) -> str:
    return f"site-{name}"


def _put_site(context, org: str, label: str) -> None:
    _router(context).sites_table.put_item(
        Item={
            "site_id": _site_id(label),
            "site_key": f"key-{label}",
            "label": label,
            "org_id": _org(org),
            "allowed_origins": [],
            "disabled": False,
            "created_at": "2026-12-01T00:00:00Z",
        }
    )


def _call(context, method: str, path: str, headers, **kwargs) -> None:
    context.cloud_response = _router(context).call(
        method, path, headers=headers, **kwargs
    )


def _body(context) -> dict:
    return json.loads(context.cloud_response["body"])


def _stored(context, label: str) -> dict:
    return _router(context).sites_table.get_item(Key={"site_id": _site_id(label)})[
        "Item"
    ]


@given('"{person}" is a member of the organization "{org}"')
def step_member(context, person: str, org: str) -> None:
    if not hasattr(context, "memberships"):
        context.memberships = {}
    context.memberships.setdefault(person, []).append(org)


@given('the organization "{org}" has a site "{label}"')
def step_org_site(context, org: str, label: str) -> None:
    if not hasattr(context, "memberships"):
        context.memberships = {}
    _put_site(context, org, label)


@given(
    'the site "{label}" has a finished narration "{first}" and then a finished narration "{second}"'
)
def step_finished_narrations(context, label: str, first: str, second: str) -> None:
    for day, name in enumerate((first, second), start=1):
        _router(context).jobs_table.put_item(
            Item={
                "content_hash": f"hash-{name}",
                "kind": "speech",
                "status": "done",
                "text": f"Narration {name}.",
                "site_id": _site_id(label),
                "site_key": f"key-{label}",
                "job_token": f"token-{name}",
                "audio_key": f"audio/hash-{name}.wav",
                "worker_type": "local",
                "created_at": f"2026-12-0{day}T00:00:00Z",
                "completed_at": f"2026-12-0{day}T00:01:00Z",
            }
        )


@when('"{person}" creates a site "{label}" for "{org}"')
def step_create(context, person: str, label: str, org: str) -> None:
    _call(
        context,
        "POST",
        "/sites",
        _headers(context, person),
        body={"label": label, "org_id": _org(org)},
    )


@when('"{person}" creates a site "{label}" with no organization')
def step_create_no_org(context, person: str, label: str) -> None:
    _call(context, "POST", "/sites", _headers(context, person), body={"label": label})


@when('"{person}" reads the site "{label}"')
def step_read(context, person: str, label: str) -> None:
    _call(
        context,
        "GET",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        path_parameters={"id": _site_id(label)},
    )


@when('an operator reads the site "{label}"')
def step_operator_read(context, label: str) -> None:
    _call(
        context,
        "GET",
        f"/sites/{_site_id(label)}",
        operator_headers(),
        path_parameters={"id": _site_id(label)},
    )


@when('"{person}" lists the sites')
def step_list(context, person: str) -> None:
    _call(context, "GET", "/sites", _headers(context, person))


@when('"{person}" lists the sites of "{org}"')
def step_list_org(context, person: str, org: str) -> None:
    _call(
        context,
        "GET",
        "/sites",
        _headers(context, person),
        query={"org_id": _org(org)},
    )


@when("someone with no token lists the sites")
def step_list_no_token(context) -> None:
    _call(context, "GET", "/sites", {})


@when("an operator lists all sites")
def step_operator_list(context) -> None:
    _call(context, "GET", "/sites", operator_headers())


@when('"{person}" renames the site "{label}"')
def step_rename(context, person: str, label: str) -> None:
    _call(
        context,
        "PATCH",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        body={"label": "Renamed"},
        path_parameters={"id": _site_id(label)},
    )


@when('"{person}" deletes the site "{label}"')
def step_delete(context, person: str, label: str) -> None:
    _call(
        context,
        "DELETE",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        path_parameters={"id": _site_id(label)},
    )


@when('"{person}" lists the narrations of the site "{label}"')
def step_narrations(context, person: str, label: str) -> None:
    _call(
        context,
        "GET",
        f"/sites/{_site_id(label)}/narrations",
        _headers(context, person),
        path_parameters={"id": _site_id(label)},
    )


@when('"{person}" regenerates the narration "{name}" of the site "{label}"')
def step_regenerate(context, person: str, name: str, label: str) -> None:
    _call(
        context,
        "POST",
        f"/sites/{_site_id(label)}/narrations/hash-{name}/regenerate",
        _headers(context, person),
        body={},
        path_parameters={"id": _site_id(label), "hash": f"hash-{name}"},
    )


@when('"{person}" sets the origins of "{label}" to "{first}" and "{second}"')
def step_origins(context, person: str, label: str, first: str, second: str) -> None:
    _call(
        context,
        "PATCH",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        body={"allowed_origins": [first, second]},
        path_parameters={"id": _site_id(label)},
    )
    assert context.cloud_response["statusCode"] == 200, context.cloud_response


@when('"{person}" sets the voice of "{label}" to "{voice}"')
def step_voice(context, person: str, label: str, voice: str) -> None:
    _call(
        context,
        "PATCH",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        body={"voice_id": voice},
        path_parameters={"id": _site_id(label)},
    )
    assert context.cloud_response["statusCode"] == 200, context.cloud_response


@when('"{person}" sends the body {body} to change "{label}"')
def step_send_body(context, person: str, body: str, label: str) -> None:
    _call(
        context,
        "PATCH",
        f"/sites/{_site_id(label)}",
        _headers(context, person),
        raw_body=body.replace("<acme>", _org("acme")),
        path_parameters={"id": _site_id(label)},
    )


@then("the new site's key is returned once")
def step_key_returned(context) -> None:
    assert _body(context)["site_key"]


@then('the site "{label}" is stored as owned by "{org}"')
def step_stored_owner(context, label: str, org: str) -> None:
    sites = _router(context).sites_table.scan()["Items"]
    (site,) = [row for row in sites if row["label"] == label]
    assert site["org_id"] == _org(org)
    assert site["allowed_origins"] == []
    assert site["voice_id"] == DEFAULT_VOICE
    context.created_site_id = site["site_id"]


@then('listing sites as "{person}" shows "{label}"')
def step_listing_shows(context, person: str, label: str) -> None:
    step_list(context, person)
    assert label in [row["label"] for row in _body(context)["sites"]]


@then("the site shows its key, its allowed origins and the default voice")
def step_site_detail(context) -> None:
    body = _body(context)
    assert body["site_key"].startswith("key-")
    assert body["allowed_origins"] == []
    assert body["voice_id"] == DEFAULT_VOICE
    assert body["cloud_enabled"] is False


@then('the listed sites are "{first}" and "{second}"')
def step_listed_two(context, first: str, second: str) -> None:
    labels = sorted(row["label"] for row in _body(context)["sites"])
    assert labels == sorted([first, second]), labels


@then('the listed sites are "{label}"')
def step_listed_one(context, label: str) -> None:
    labels = [row["label"] for row in _body(context)["sites"]]
    assert labels == [label], labels


@then("no listed site shows a key")
def step_no_keys(context) -> None:
    assert all("site_key" not in row for row in _body(context)["sites"])


@then("no site is stored")
def step_none_stored(context) -> None:
    assert _router(context).sites_table.scan()["Items"] == []


@then('the site "{label}" is unchanged')
def step_unchanged(context, label: str) -> None:
    site = _stored(context, label)
    assert site["label"] == label
    assert site["allowed_origins"] == []


@then('the site "{label}" allows only "{first}" and "{second}"')
def step_allows(context, label: str, first: str, second: str) -> None:
    assert _stored(context, label)["allowed_origins"] == [first, second]


@then('the site "{label}" speaks with "{voice}"')
def step_speaks(context, label: str, voice: str) -> None:
    assert _stored(context, label)["voice_id"] == voice


@then('the site "{label}" still has cloud off')
def step_cloud_off(context, label: str) -> None:
    site = _stored(context, label)
    assert site.get("cloud_enabled") is not True
    assert site.get("account_id") is None


@then('the site "{label}" is gone')
def step_gone(context, label: str) -> None:
    items = _router(context).sites_table.scan()["Items"]
    assert _site_id(label) not in [row["site_id"] for row in items]


@then('the narrations are "{first}" then "{second}"')
def step_order(context, first: str, second: str) -> None:
    hashes = [row["content_hash"] for row in _body(context)["jobs"]]
    assert hashes == [f"hash-{first}", f"hash-{second}"], hashes


@then("every finished narration has a permanent audio link")
def step_links(context) -> None:
    for row in _body(context)["jobs"]:
        assert (
            row["audio_url"]
            == f"https://audio.example.com/audio/{row['content_hash']}.wav"
        )


@then("no narration shows a job token or a site key")
def step_no_secrets(context) -> None:
    text = context.cloud_response["body"]
    assert "token-" not in text and "key-Acme" not in text
    assert "job_token" not in text and "site_key" not in text


@then('the narration "{name}" is pending again')
def step_pending(context, name: str) -> None:
    item = _router(context).jobs_table.get_item(Key={"content_hash": f"hash-{name}"})[
        "Item"
    ]
    assert item["status"] == "pending"
    assert "audio_key" not in item


@then('the narration "{name}" is still finished')
def step_still_done(context, name: str) -> None:
    item = _router(context).jobs_table.get_item(Key={"content_hash": f"hash-{name}"})[
        "Item"
    ]
    assert item["status"] == "done"
