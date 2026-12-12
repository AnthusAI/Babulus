"""Steps that run the operator, bootstrap and settings scripts on a fake aws."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from behave import given, then, when
from support import fake_aws

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
DEPLOY_DIR = REPOSITORY_ROOT / "infra" / "control-plane-deploy"
OPERATOR_SCRIPT = DEPLOY_DIR / "add-operator.sh"
BOOTSTRAP_SCRIPT = DEPLOY_DIR / "bootstrap.sh"
WRITE_CONTEXT_SCRIPT = DEPLOY_DIR / "write-deploy-context.sh"

# Built, not written out, so no account id appears in the repository.
ACCOUNT = "4" * 12
OTHER_ACCOUNT = "5" * 12
CONTEXT = {
    "bootstrap_bucket_name": "spec-assets-bucket",
    "budget_alert_email": "spec-alerts@example.com",
    "spend_ceiling_per_day": "spec-ceiling-value-91",
}
POOL_PARAMETER = "/babulus/studio/main/auth/user-pool-id"
STUDIO_POOL = {"Name": "amplifyAuthUserPool-spec", "Id": "us-east-1_Studio"}
OTHER_POOL = {"Name": "amplifyAuthUserPool-other", "Id": "us-east-1_Other"}
OLD_CONTROL_PLANE_POOL = {"Name": "BabulusUserPool-spec", "Id": "us-east-1_Control"}
PERSON = "person@example.com"
PERSON_USER = {"Username": "Google_1001", "email": PERSON}


def _remember(context, account) -> None:
    context.fake_aws = account
    context.context_before = account.state()["context"]
    context.script_result = None


def _studio_account(context, *, pools, groups, members=None, published=True) -> None:
    account = fake_aws.install(
        ACCOUNT,
        pools=pools,
        users=[PERSON_USER],
        groups=groups,
        parameters={POOL_PARAMETER: STUDIO_POOL["Id"]} if published else {},
    )
    if members:
        state = account.state()
        state["members"] = members
        account.state_path.write_text(json.dumps(state), encoding="utf-8")
    _remember(context, account)


@given(
    "a fake AWS account with the Studio pool, its operators group and a user who has signed in with Google"
)
def step_studio_pool_group_user(context) -> None:
    _studio_account(
        context,
        pools=[STUDIO_POOL],
        groups={STUDIO_POOL["Id"]: ["operators"]},
    )


@given(
    "a fake AWS account with the Studio pool without an operators group and a user who has signed in with Google"
)
def step_studio_pool_no_group(context) -> None:
    _studio_account(context, pools=[STUDIO_POOL], groups={})


@given("a fake AWS account where the Studio has not published its pool")
def step_studio_unpublished(context) -> None:
    _studio_account(context, pools=[STUDIO_POOL], groups={}, published=False)


@given(
    "a fake AWS account with another pool beside the Studio pool and a user who has signed in with Google"
)
def step_other_pool(context) -> None:
    _studio_account(
        context,
        pools=[OTHER_POOL, STUDIO_POOL],
        groups={
            OTHER_POOL["Id"]: ["operators"],
            STUDIO_POOL["Id"]: ["operators"],
        },
    )


@given("a fake AWS account with the Studio pool and an operator")
def step_studio_operator(context) -> None:
    _studio_account(
        context,
        pools=[STUDIO_POOL],
        groups={STUDIO_POOL["Id"]: ["operators"]},
        members=[PERSON_USER["Username"]],
    )


@given(
    "a fake AWS account with the Studio pool and a control plane pool from an earlier deploy"
)
def step_old_pool(context) -> None:
    _studio_account(
        context,
        pools=[STUDIO_POOL, OLD_CONTROL_PLANE_POOL],
        groups={STUDIO_POOL["Id"]: ["operators"]},
    )


@given("a fake AWS account whose deploy context already holds other settings")
def step_account_with_context(context) -> None:
    _remember(
        context,
        fake_aws.install(ACCOUNT, context_json=json.dumps({**CONTEXT, "extra": "x"})),
    )


@when("a person writes new private settings")
def step_write_settings(context) -> None:
    values_file = context.fake_aws.root / "values.json"
    context.new_settings = {"bootstrap_bucket_name": "other-bucket"}
    values_file.write_text(json.dumps(context.new_settings), encoding="utf-8")
    context.script_result = context.fake_aws.run(
        WRITE_CONTEXT_SCRIPT, ["--account", ACCOUNT, "--values", str(values_file)]
    )


@then("the stored deploy context is exactly the new settings")
def step_context_exact(context) -> None:
    assert json.loads(context.fake_aws.state()["context"]) == context.new_settings


def _run_operator(context, account: str, email: str, *extra: str) -> None:
    context.script_result = context.fake_aws.run(
        OPERATOR_SCRIPT, ["--account", account, "--email", email, *extra]
    )


@when("a person runs the operator script for a different account to add that user")
def step_operator_wrong_account(context) -> None:
    _run_operator(context, OTHER_ACCOUNT, PERSON)


@when("a person runs the operator script to add that user")
def step_operator_add(context) -> None:
    _run_operator(context, ACCOUNT, PERSON)


@when("a person runs the operator script to add someone who has never signed in")
def step_operator_add_stranger(context) -> None:
    _run_operator(context, ACCOUNT, "stranger@example.com")


@when("a person runs the operator script to remove that user")
def step_operator_remove(context) -> None:
    _run_operator(context, ACCOUNT, PERSON, "--remove")


@when("a person plans the deploy roles with the bootstrap script")
def step_bootstrap_plan(context) -> None:
    context.script_result = context.fake_aws.run(
        BOOTSTRAP_SCRIPT, ["--account", ACCOUNT, "--plan-only"]
    )


def _output(context) -> str:
    result = context.script_result
    return result.stdout + result.stderr


@then("the script exits with status {status:d}")
def step_exit_status(context, status: int) -> None:
    assert context.script_result.returncode == status, (
        context.script_result.returncode,
        _output(context),
    )


@then("nobody is in the operators group")
def step_nobody_operator(context) -> None:
    assert context.fake_aws.state()["members"] == []


@then("no group was created")
def step_no_group_created(context) -> None:
    assert not context.fake_aws.calls_to("cognito-idp", "create-group")


@then("that user is in the operators group")
def step_user_is_operator(context) -> None:
    assert context.fake_aws.state()["members"] == [PERSON_USER["Username"]]


@then("the output says the person must sign in once with Google first")
def step_sign_in_first(context) -> None:
    assert "sign in" in _output(context)
    assert "Google" in _output(context)


@then("the output says the Studio must be deployed first")
def step_deploy_studio_first(context) -> None:
    assert "Deploy the Studio first" in _output(context) or (
        "deploy the Studio first" in _output(context)
    ), _output(context)


@then("every pool call named the Studio pool")
def step_pool_calls_studio(context) -> None:
    calls = [c for c in context.fake_aws.calls() if c["argv"][0] == "cognito-idp"]
    pool_calls = [c for c in calls if "--user-pool-id" in c["argv"]]
    assert pool_calls
    for call in pool_calls:
        position = call["argv"].index("--user-pool-id") + 1
        assert call["argv"][position] == STUDIO_POOL["Id"], call["argv"]


def _change_set_parameters(context) -> list[str]:
    assert context.script_result.returncode == 0, _output(context)
    (call,) = context.fake_aws.calls_to("cloudformation", "create-change-set")
    return [a for a in call["argv"] if a.startswith("ParameterKey=")]


@then("the change set protects only the Studio pool")
def step_protects_only_studio(context) -> None:
    protected = [
        p
        for p in _change_set_parameters(context)
        if p.startswith("ParameterKey=ProtectedUserPoolArns,")
    ]
    assert len(protected) == 1, protected
    assert STUDIO_POOL["Id"] in protected[0], protected[0]
    assert OLD_CONTROL_PLANE_POOL["Id"] not in protected[0], protected[0]


@then("the change set is created without a Google secret parameter")
def step_no_google_parameter(context) -> None:
    assert not [p for p in _change_set_parameters(context) if "Google" in p]


@given("the operator script is read")
def step_read_script(context) -> None:
    context.script_text = OPERATOR_SCRIPT.read_text(encoding="utf-8")


@then("the script runs under bash with strict settings and valid syntax")
def step_script_strict(context) -> None:
    text = context.script_text
    assert text.startswith("#!/usr/bin/env bash\n")
    assert "\nset -euo pipefail\n" in text
    subprocess.run(["bash", "-n", str(OPERATOR_SCRIPT)], check=True)


@then("no variable in the script is written without braces")
def step_script_braced(context) -> None:
    unbraced = re.findall(r"\$(?!\{|\()[A-Za-z_0-9@#?*!-]", context.script_text)
    assert not unbraced, unbraced


@then("the script holds no twelve digit account id or email address")
def step_script_no_identifiers(context) -> None:
    assert not re.search(r"\b\d{12}\b", context.script_text)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", context.script_text)


@given("the setup guide for sign-in and operators is read")
def step_read_guide(context) -> None:
    guide = REPOSITORY_ROOT / "docs" / "new-account-setup.md"
    context.guide_text = guide.read_text(encoding="utf-8")


@then(
    "the guide names the Studio sign-in check, bootstrap.sh, the deploy, the first sign-in and add-operator.sh in that order"
)
def step_guide_order(context) -> None:
    text = context.guide_text
    headings = [
        text.index("## 8. Check the Studio published its sign-in"),
        text.index("infra/control-plane-deploy/bootstrap.sh --account"),
        text.index("## 10. Deploy the control plane"),
        text.index("## 11. Sign in once"),
        text.index("infra/control-plane-deploy/add-operator.sh --account"),
    ]
    assert headings == sorted(headings), headings


@then("the guide no longer names a Google client script")
def step_guide_no_google_script(context) -> None:
    assert "set-google-client" not in context.guide_text
