"""CDK assertions for the permanent audio links (CloudFront with OAC)."""

from __future__ import annotations

from aws_cdk import App, Environment
from aws_cdk.assertions import Match, Template
from stacks.backend import BackendStack


def _synth_template() -> Template:
    app = App()
    stack = BackendStack(
        app,
        "TestBackend",
        env=Environment(account="123456789012", region="us-east-1"),
    )
    return Template.from_stack(stack)


def test_router_gets_the_distribution_domain() -> None:
    """The router Lambda builds links from the distribution's domain name."""
    template = _synth_template()
    (distribution_id,) = template.find_resources("AWS::CloudFront::Distribution")

    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "handler.handler",
            "Environment": {
                "Variables": Match.object_like(
                    {
                        "CLOUDFRONT_DOMAIN": {
                            "Fn::GetAtt": [distribution_id, "DomainName"]
                        }
                    }
                )
            },
        },
    )


def test_distribution_reads_the_private_bucket_through_origin_access_control() -> None:
    """The bucket stays private and only the distribution may read it."""
    template = _synth_template()

    template.resource_count_is("AWS::CloudFront::OriginAccessControl", 1)
    template.has_resource_properties(
        "AWS::S3::BucketPolicy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Action": "s3:GetObject",
                                "Effect": "Allow",
                                "Principal": {"Service": "cloudfront.amazonaws.com"},
                                "Condition": {
                                    "StringEquals": {"AWS:SourceArn": Match.any_value()}
                                },
                            }
                        )
                    ]
                )
            }
        },
    )
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            }
        },
    )


def test_links_are_cached_for_a_year_as_immutable() -> None:
    """Content-hash keys never change, so the files carry a long cache header."""
    template = _synth_template()

    template.has_resource_properties(
        "AWS::CloudFront::ResponseHeadersPolicy",
        {
            "ResponseHeadersPolicyConfig": {
                "CustomHeadersConfig": {
                    "Items": [
                        {
                            "Header": "Cache-Control",
                            "Override": True,
                            "Value": "public, max-age=31536000, immutable",
                        }
                    ]
                }
            }
        },
    )


def test_cdn_may_read_only_audio_and_video_prefixes() -> None:
    """The CloudFront grant covers audio/* and video/* and nothing else."""
    template = _synth_template()

    grants = [
        statement
        for policy in template.find_resources("AWS::S3::BucketPolicy").values()
        for statement in policy["Properties"]["PolicyDocument"]["Statement"]
        if statement.get("Principal") == {"Service": "cloudfront.amazonaws.com"}
    ]
    assert len(grants) == 1, grants
    resources = grants[0]["Resource"]
    assert isinstance(resources, list) and len(resources) == 2, resources
    suffixes = sorted(item["Fn::Join"][1][-1] for item in resources)
    assert suffixes == ["/audio/*", "/video/*"], suffixes
