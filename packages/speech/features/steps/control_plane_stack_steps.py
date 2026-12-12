"""Steps that check the synthesized control plane stack's names and sign-in."""

from __future__ import annotations

import json
import subprocess
import sys

from behave import given, then
from support.fallback_machine import CONTROL_PLANE

SYNTHESIZE_APP_SCRIPT = (
    "import json, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import app as control_plane_app\n"
    "assembly = control_plane_app.app.synth()\n"
    "print(json.dumps([\n"
    "    {'name': s.stack_name, 'template': s.template} for s in assembly.stacks\n"
    "]))\n"
)


@given("the control plane app is synthesized")
def step_synthesize_app(context) -> None:
    completed = subprocess.run(
        [sys.executable, "-c", SYNTHESIZE_APP_SCRIPT, str(CONTROL_PLANE)],
        capture_output=True,
        text=True,
        check=True,
        cwd=str(CONTROL_PLANE),
    )
    context.synthesized_stacks = json.loads(completed.stdout.strip().splitlines()[-1])


def _only_stack(context) -> dict:
    stacks = context.synthesized_stacks
    assert len(stacks) == 1, [stack["name"] for stack in stacks]
    return stacks[0]


def _resources_of(context, resource_type: str) -> list:
    resources = _only_stack(context)["template"]["Resources"].values()
    return [r for r in resources if r["Type"] == resource_type]


@then('the stack is named "{name}"')
def step_stack_name(context, name: str) -> None:
    assert _only_stack(context)["name"] == name, _only_stack(context)["name"]


@then('the worker image repository is named "{name}"')
def step_repository_name(context, name: str) -> None:
    repositories = _resources_of(context, "AWS::ECR::Repository")
    names = [r["Properties"]["RepositoryName"] for r in repositories]
    assert names == [name], names


@then("the worker image repository expires images beyond the newest {count:d}")
def step_repository_keeps_newest(context, count: int) -> None:
    (repository,) = _resources_of(context, "AWS::ECR::Repository")
    policy = json.loads(
        repository["Properties"]["LifecyclePolicy"]["LifecyclePolicyText"]
    )
    (rule,) = policy["rules"]
    assert rule["selection"]["countType"] == "imageCountMoreThan", rule
    assert rule["selection"]["countNumber"] == count, rule
    assert rule["action"]["type"] == "expire", rule


COGNITO_AND_SECRET_TYPES = (
    "AWS::Cognito::UserPool",
    "AWS::Cognito::UserPoolClient",
    "AWS::Cognito::UserPoolIdentityProvider",
    "AWS::Cognito::UserPoolDomain",
)


@then("the stack has no Cognito user pool, app client, identity provider or domain")
def step_no_cognito(context) -> None:
    for resource_type in COGNITO_AND_SECRET_TYPES:
        assert not _resources_of(context, resource_type), resource_type


@then("the stack has no Secrets Manager secret")
def step_no_secret(context) -> None:
    assert not _resources_of(context, "AWS::SecretsManager::Secret")


def _parameter_reading(context, ssm_name: str) -> str:
    parameters = _only_stack(context)["template"]["Parameters"]
    matches = [
        logical_id
        for logical_id, definition in parameters.items()
        if definition["Type"].startswith("AWS::SSM::Parameter::Value<")
        and definition["Default"] == ssm_name
    ]
    assert len(matches) == 1, (ssm_name, matches)
    return matches[0]


def _the_jwt_authorizer(context) -> dict:
    authorizers = _resources_of(context, "AWS::ApiGatewayV2::Authorizer")
    assert len(authorizers) == 1, authorizers
    assert authorizers[0]["Properties"]["AuthorizerType"] == "JWT"
    return authorizers[0]["Properties"]["JwtConfiguration"]


@then(
    'the API has one JWT authorizer whose issuer is built from the SSM parameter "{name}"'
)
def step_issuer_from_ssm(context, name: str) -> None:
    issuer = json.dumps(_the_jwt_authorizer(context)["Issuer"])
    assert f'"Ref": "{_parameter_reading(context, name)}"' in issuer, issuer
    assert "https://cognito-idp." in issuer, issuer


@then('that authorizer\'s audiences come from the SSM parameter "{name}"')
def step_audience_from_ssm(context, name: str) -> None:
    audience = _the_jwt_authorizer(context)["Audience"]
    assert audience == {
        "Fn::Split": [",", {"Ref": _parameter_reading(context, name)}]
    }, audience


@then("the router's user pool and allowed clients are the same SSM parameters")
def step_router_same_parameters(context) -> None:
    functions = {
        key: value
        for key, value in _only_stack(context)["template"]["Resources"].items()
        if value["Type"] == "AWS::Lambda::Function"
    }
    router = next(v for k, v in functions.items() if k.startswith("RouterFn"))
    variables = router["Properties"]["Environment"]["Variables"]
    assert variables["USER_POOL_ID"] == {
        "Ref": _parameter_reading(context, "/babulus/studio/main/auth/user-pool-id")
    }
    assert variables["ALLOWED_CLIENT_IDS"] == {
        "Ref": _parameter_reading(context, "/babulus/studio/main/auth/client-ids")
    }


@then("no authorizer function remains")
def step_no_authorizer_function(context) -> None:
    resources = _only_stack(context)["template"]["Resources"]
    assert not [k for k in resources if k.startswith("AuthorizerFn")]


@then('the route "{route_key}" requires the JWT authorizer')
def step_route_authorized(context, route_key: str) -> None:
    routes = [
        r
        for r in _resources_of(context, "AWS::ApiGatewayV2::Route")
        if r["Properties"]["RouteKey"] == route_key
    ]
    assert len(routes) == 1, route_key
    assert routes[0]["Properties"]["AuthorizationType"] == "JWT", route_key


@then("the API allows the PATCH method from a browser")
def step_cors_patch(context) -> None:
    apis = _resources_of(context, "AWS::ApiGatewayV2::Api")
    assert apis
    assert "PATCH" in apis[0]["Properties"]["CorsConfiguration"]["AllowMethods"]


@then("the CDN may read only the audio and video prefixes of the audio bucket")
def step_cdn_scoped_grant(context) -> None:
    grants = [
        statement
        for policy in _resources_of(context, "AWS::S3::BucketPolicy")
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if statement.get("Principal") == {"Service": "cloudfront.amazonaws.com"}
    ]
    assert len(grants) == 1, grants
    resources = grants[0]["Resource"]
    suffixes = sorted(item["Fn::Join"][1][-1] for item in resources)
    assert suffixes == ["/audio/*", "/video/*"], suffixes
