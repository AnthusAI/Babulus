"""Steps that drive the real worker client against the real router, in memory."""

from __future__ import annotations

import json
from typing import Any

import httpx
from behave import given, then, when
from support.operator_tokens import operator_access_token

from babulus_speech.api import BabulusApiError, BabulusClient

PENDING_JOB_HASH = "operator-auth-pending-job"
PENDING_JOB_TOKEN = "single-use-job-token-for-operator-auth"
OWNER = "local:studio-worker"
BATCH_OWNER = "batch:spec-runner"


class _FixedToken:
    """Stands in for the stored ``babulus login`` session: it hands out one token."""

    def __init__(self, token: str) -> None:
        self._token = token

    def access_token(self) -> str:
        return self._token

    def refresh(self) -> None:
        return None


class _RouterClient(BabulusClient):
    """The worker's real client, with its HTTP calls answered by the router."""

    def __init__(self, context, **kwargs: Any) -> None:
        super().__init__(base_url="https://api.example.test", **kwargs)
        self._context = context

    def _send(self, method, url, *, headers, json_body) -> httpx.Response:
        path = url.removeprefix(self.base_url)
        route = path.split("/")
        parameters = {"hash": route[2]} if len(route) > 2 and route[1] == "jobs" else {}
        response = self._context.operator_router.handler(
            {
                "requestContext": {"http": {"method": method}},
                "rawPath": path,
                "headers": {key.lower(): value for key, value in headers.items()},
                "body": json.dumps(json_body) if json_body is not None else None,
                "pathParameters": parameters,
                "queryStringParameters": None,
            },
            None,
        )
        context_responses = self._context.worker_responses
        context_responses.append(response["statusCode"])
        return httpx.Response(
            response["statusCode"],
            content=response["body"].encode(),
            headers=response["headers"],
        )


def _client(context, **kwargs: Any) -> None:
    context.worker_responses = []
    context.worker_error = None
    context.worker_client = _RouterClient(context, **kwargs)


@given(
    "the worker's client signs in with a Studio pool access token in the operators group"
)
def step_worker_operator(context) -> None:
    _client(context, auth=_FixedToken(operator_access_token()))


@given(
    "the worker's client signs in with a Studio pool access token for a person outside the operators group"
)
def step_worker_not_operator(context) -> None:
    _client(context, auth=_FixedToken(operator_access_token(groups=())))


@given("the Batch runner's client holds the job's single-use job token")
def step_batch_client(context) -> None:
    _client(context, token=PENDING_JOB_TOKEN)


@when("the worker's client lists, claims, renews, asks to upload and completes the job")
def step_worker_full_cycle(context) -> None:
    client = context.worker_client
    listed = client.list_claimable()
    assert [job["content_hash"] for job in listed] == [PENDING_JOB_HASH], listed
    claimed = client.claim_job(PENDING_JOB_HASH, OWNER)
    token = claimed["claim_token"]
    client.renew_claim(PENDING_JOB_HASH, OWNER, token)
    upload = client.presign_upload(PENDING_JOB_HASH, claim_token=token)
    client.mark_done(
        PENDING_JOB_HASH,
        audio_key=upload["audio_key"],
        owner=OWNER,
        claim_token=token,
    )


@when("the worker's client tries to claim the job")
def step_worker_tries_claim(context) -> None:
    try:
        context.worker_client.claim_job(PENDING_JOB_HASH, OWNER)
    except BabulusApiError as error:
        context.worker_error = error


@when("the Batch runner's client redeems the job token and claims the job")
def step_batch_redeem_and_claim(context) -> None:
    client = context.worker_client
    redeemed = client._request(
        "POST",
        f"/jobs/{PENDING_JOB_HASH}/redeem",
        json_body={"job_token": PENDING_JOB_TOKEN},
    )
    assert redeemed.get("bearer") == PENDING_JOB_TOKEN, redeemed
    client.claim_job(PENDING_JOB_HASH, BATCH_OWNER)


@then("every call was answered successfully")
def step_every_call_ok(context) -> None:
    assert context.worker_responses
    assert all(
        status == 200 for status in context.worker_responses
    ), context.worker_responses


@then('the job is done with the claim owner "{owner}"')
def step_job_done(context, owner: str) -> None:
    item = context.operator_jobs_table.get_item(Key={"content_hash": PENDING_JOB_HASH})[
        "Item"
    ]
    assert item["status"] == "done", item
    assert item["audio_key"] == f"audio/{PENDING_JOB_HASH}.wav", item
    assert owner in (item.get("claim_owner"), item.get("claimed_by")), item


@then("the worker's client is refused with status {status:d}")
def step_worker_refused(context, status: int) -> None:
    assert context.worker_error is not None
    assert context.worker_error.status_code == status, context.worker_error
