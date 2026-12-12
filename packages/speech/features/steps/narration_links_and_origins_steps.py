"""Steps for permanent narration links and site origin checks."""

from __future__ import annotations

import json
from urllib.parse import urlparse

from behave import given, then, when
from support.operator_tokens import operator_headers
from support.router_harness import start_router

JOB_TOKEN = "job-token-for-spec"


def _router(context):
    if not hasattr(context, "links_router"):
        context.links_router = start_router(context)
    return context.links_router


def _register(context, name: str, origins: list[str]) -> None:
    _router(context).sites_table.put_item(
        Item={
            "site_id": f"site-{name}",
            "site_key": f"key-{name}",
            "allowed_origins": origins,
            "daily_quota": 100,
            "disabled": False,
        }
    )
    context.links_site = name


def _headers(context, origin: str | None) -> dict[str, str]:
    headers = {"x-babulus-site-key": f"key-{context.links_site}"}
    if origin is not None:
        headers["origin"] = origin
    return headers


def _get(context, content_hash: str, headers: dict[str, str]) -> None:
    context.links_response = _router(context).call(
        "GET",
        f"/jobs/{content_hash}",
        headers=headers,
        path_parameters={"hash": content_hash},
    )


@given('a site "{name}" registered for the origin "{origin}"')
def step_registered(context, name: str, origin: str) -> None:
    _register(context, name, [origin])


@given('a site "{name}" registered with no origins')
def step_registered_none(context, name: str) -> None:
    _register(context, name, [])


@given('a finished narration with content hash "{content_hash}" for "{name}"')
def step_finished_narration(context, content_hash: str, name: str) -> None:
    context.links_hash = content_hash
    _router(context).jobs_table.put_item(
        Item={
            "content_hash": content_hash,
            "kind": "speech",
            "status": "done",
            "site_id": f"site-{name}",
            "audio_key": f"audio/{content_hash}.wav",
            "job_token": JOB_TOKEN,
        }
    )


@given('a finished video with content hash "{content_hash}"')
def step_finished_video(context, content_hash: str) -> None:
    context.links_hash = content_hash
    _router(context).jobs_table.put_item(
        Item={
            "content_hash": content_hash,
            "kind": "video",
            "status": "done",
            "output_key": f"video/{content_hash}.mp4",
        }
    )


@when('the site reads the narration from the origin "{origin}"')
def step_site_reads(context, origin: str) -> None:
    _get(context, context.links_hash, _headers(context, origin))


@when('a worker reads the narration with the job token from the origin "{origin}"')
def step_worker_reads(context, origin: str) -> None:
    _get(
        context,
        context.links_hash,
        {"x-babulus-job-token": JOB_TOKEN, "origin": origin},
    )


@when("an operator reads the video")
def step_operator_reads(context) -> None:
    _get(context, context.links_hash, operator_headers())


def _create(context, origin: str | None) -> None:
    context.links_response = _router(context).call(
        "POST",
        "/jobs",
        headers=_headers(context, origin),
        body={"text": "Hello from the spec."},
    )


@when('the site creates a narration from the origin "{origin}"')
def step_site_creates(context, origin: str) -> None:
    _create(context, origin)


@when("the site creates a narration with no origin")
def step_site_creates_no_origin(context) -> None:
    _create(context, None)


@then("the narration request is accepted")
def step_accepted(context) -> None:
    response = context.links_response
    assert response["statusCode"] in (200, 201), response


@then('the narration request is refused with "{error}"')
def step_refused(context, error: str) -> None:
    response = context.links_response
    assert response["statusCode"] == 403, response
    assert json.loads(response["body"])["error"] == error, response


@then('the audio link is "{url}"')
def step_audio_link(context, url: str) -> None:
    body = json.loads(context.links_response["body"])
    assert body["audio_url"] == url, body


@then('the output link is "{url}"')
def step_output_link(context, url: str) -> None:
    body = json.loads(context.links_response["body"])
    assert body["output_url"] == url, body


@then("the audio link carries no expiry or signature")
def step_no_signature(context) -> None:
    body = json.loads(context.links_response["body"])
    assert urlparse(body["audio_url"]).query == "", body
