"""CDK assertions for org-owned sites: the indexes and routes they need."""

from __future__ import annotations

from aws_cdk import App, Environment
from aws_cdk.assertions import Match, Template
from stacks.backend import BackendStack


def _template() -> Template:
    stack = BackendStack(
        App(),
        "TestBackend",
        env=Environment(account="123456789012", region="us-east-1"),
    )
    return Template.from_stack(stack)


def _index_names(template: Template) -> set[str]:
    names: set[str] = set()
    for table in template.find_resources("AWS::DynamoDB::Table").values():
        for index in table["Properties"].get("GlobalSecondaryIndexes", []):
            names.add(index["IndexName"])
    return names


def test_sites_are_indexed_by_org_and_jobs_by_site() -> None:
    """Listing an org's sites and a site's narrations are queries, not scans."""
    names = _index_names(_template())
    assert {"org_id-index", "site_id-created_at-index"} <= names


def test_member_routes_sit_behind_the_jwt_authorizer() -> None:
    """Every site route needs a Studio-pool token before any Lambda runs."""
    template = _template()
    for route_key in (
        "GET /sites/{id}",
        "GET /sites/{id}/narrations",
        "POST /sites/{id}/narrations/{hash}/regenerate",
    ):
        template.has_resource_properties(
            "AWS::ApiGatewayV2::Route",
            {
                "RouteKey": route_key,
                "AuthorizationType": "JWT",
                "AuthorizerId": Match.any_value(),
            },
        )
