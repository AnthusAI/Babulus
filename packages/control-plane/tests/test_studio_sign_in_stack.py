"""CDK assertions for the one sign-in: tokens come from the Studio user pool."""

from __future__ import annotations

import json
from typing import Any

from aws_cdk import App, Environment
from aws_cdk.assertions import Match, Template
from stacks.backend import DEFAULT_STUDIO_AUTH_SSM_PREFIX, BackendStack

OLD_POOL_RESOURCE_TYPES = (
    "AWS::Cognito::UserPool",
    "AWS::Cognito::UserPoolClient",
    "AWS::Cognito::UserPoolDomain",
    "AWS::Cognito::UserPoolIdentityProvider",
    "AWS::SecretsManager::Secret",
)


def _template(**context: str) -> Template:
    app = App(context=context)
    stack = BackendStack(
        app,
        "TestBackend",
        env=Environment(account="123456789012", region="us-east-1"),
    )
    return Template.from_stack(stack)


def _ssm_parameters(template: Template) -> dict[str, str]:
    """Return CloudFormation parameter logical id -> the SSM name it reads."""
    return {
        logical_id: definition["Default"]
        for logical_id, definition in template.to_json()["Parameters"].items()
        if definition["Type"].startswith("AWS::SSM::Parameter::Value<")
        and "studio" in definition["Default"]
    }


def _parameter_for(template: Template, name: str) -> str:
    matches = [k for k, v in _ssm_parameters(template).items() if v == name]
    assert len(matches) == 1, (name, _ssm_parameters(template))
    return matches[0]


def test_the_control_plane_owns_no_user_pool_or_google_secret() -> None:
    """The old pool, its domain, Google provider, clients and secret are gone."""
    template = _template()
    for resource_type in OLD_POOL_RESOURCE_TYPES:
        assert template.find_resources(resource_type) == {}, resource_type
    outputs = template.to_json().get("Outputs", {})
    assert not {"UserPoolId", "UserPoolClientId", "WebConsoleClientId"} & set(outputs)
    assert "GoogleOAuthSecretArn" not in outputs


def test_the_jwt_authorizer_points_at_the_ssm_provided_studio_pool() -> None:
    """Issuer and audiences are built from the SSM parameters the Studio writes."""
    template = _template()
    pool_param = _parameter_for(
        template, f"{DEFAULT_STUDIO_AUTH_SSM_PREFIX}/user-pool-id"
    )
    clients_param = _parameter_for(
        template, f"{DEFAULT_STUDIO_AUTH_SSM_PREFIX}/client-ids"
    )
    authorizers = template.find_resources("AWS::ApiGatewayV2::Authorizer")
    assert len(authorizers) == 1
    props = next(iter(authorizers.values()))["Properties"]
    assert props["AuthorizerType"] == "JWT"
    assert props["IdentitySource"] == ["$request.header.Authorization"]
    issuer = json.dumps(props["JwtConfiguration"]["Issuer"])
    assert f'"Ref": "{pool_param}"' in issuer
    assert "cognito-idp." in issuer
    audience = props["JwtConfiguration"]["Audience"]
    assert audience == {"Fn::Split": [",", {"Ref": clients_param}]}


def test_the_ssm_prefix_can_be_set_for_another_studio_deployment() -> None:
    """A different Studio deployment is chosen with context, not code."""
    template = _template(studio_auth_ssm_prefix="/babulus/studio/other/auth/")
    names = set(_ssm_parameters(template).values())
    assert names == {
        "/babulus/studio/other/auth/user-pool-id",
        "/babulus/studio/other/auth/client-ids",
    }


def test_operator_routes_use_the_jwt_authorizer_and_job_routes_do_not() -> None:
    """Operator routes need a Studio token; Batch job-token routes carry none."""
    template = _template()
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    by_key = {r["Properties"]["RouteKey"]: r["Properties"] for r in routes.values()}
    for key in ("GET /admin/overview", "GET /jobs/claimable", "PATCH /sites/{id}"):
        assert by_key[key]["AuthorizationType"] == "JWT", key
    for key in (
        "POST /jobs/{hash}/redeem",
        "PUT /jobs/{hash}/claim",
        "PUT /jobs/{hash}/done",
        "PUT /jobs/{hash}/failed",
        "POST /jobs/{hash}/presign-upload",
        "POST /alerts/session",
    ):
        assert by_key[key].get("AuthorizationType", "NONE") == "NONE", key


def test_no_authorizer_function_remains_and_the_router_verifies_groups() -> None:
    """Only the router checks tokens in code; it gets the Studio pool and clients."""
    template = _template()
    functions = template.find_resources("AWS::Lambda::Function")
    assert not [key for key in functions if key.startswith("AuthorizerFn")]
    layers = [
        key
        for key in template.find_resources("AWS::Lambda::LayerVersion")
        if key.startswith("OperatorAuthLayer")
    ]
    assert len(layers) == 1
    pool_param = _parameter_for(
        template, f"{DEFAULT_STUDIO_AUTH_SSM_PREFIX}/user-pool-id"
    )
    clients_param = _parameter_for(
        template, f"{DEFAULT_STUDIO_AUTH_SSM_PREFIX}/client-ids"
    )
    router_key = next(key for key in functions if key.startswith("RouterFn"))
    props = functions[router_key]["Properties"]
    assert {"Ref": layers[0]} in props["Layers"]
    variables = props["Environment"]["Variables"]
    assert variables["USER_POOL_ID"] == {"Ref": pool_param}
    assert variables["ALLOWED_CLIENT_IDS"] == {"Ref": clients_param}


def test_the_router_may_only_list_users_on_the_studio_pool() -> None:
    """The session alert's lookup is read-only and limited to the Studio pool."""
    template = _template()
    template.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Action": "cognito-idp:ListUsers",
                                "Effect": "Allow",
                                "Resource": Match.any_value(),
                            }
                        )
                    ]
                )
            }
        },
    )
    statements: list[Any] = [
        statement
        for policy in template.find_resources("AWS::IAM::Policy").values()
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
    ]
    cognito = [
        s for s in statements if "cognito-idp" in json.dumps(s.get("Action", ""))
    ]
    assert len(cognito) == 1
    assert cognito[0]["Action"] == "cognito-idp:ListUsers"
    assert "userpool/" in json.dumps(cognito[0]["Resource"])
