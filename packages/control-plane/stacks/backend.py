"""Babulus backend CDK stack: API, DynamoDB mutex, Cognito, Batch fallback, budgets."""

from __future__ import annotations

import re
from pathlib import Path

from aws_cdk import aws_cloudwatch as cloudwatch
from aws_cdk import aws_cloudwatch_actions as cloudwatch_actions
from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    SecretValue,
    Stack,
)
from aws_cdk import (
    aws_apigatewayv2 as apigwv2,
)
from aws_cdk import (
    aws_apigatewayv2_authorizers as apigwv2_auth,
)
from aws_cdk import (
    aws_apigatewayv2_integrations as apigwv2_integrations,
)
from aws_cdk import (
    aws_batch as batch,
)
from aws_cdk import (
    aws_budgets as budgets,
)
from aws_cdk import (
    aws_cloudfront as cloudfront,
)
from aws_cdk import (
    aws_cloudfront_origins as origins,
)
from aws_cdk import (
    aws_cognito as cognito,
)
from aws_cdk import (
    aws_dynamodb as dynamodb,
)
from aws_cdk import (
    aws_ec2 as ec2,
)
from aws_cdk import (
    aws_ecr as ecr,
)
from aws_cdk import (
    aws_events as events,
)
from aws_cdk import (
    aws_events_targets as targets,
)
from aws_cdk import (
    aws_iam as iam,
)
from aws_cdk import (
    aws_lambda as lambda_,
)
from aws_cdk import (
    aws_logs as logs,
)
from aws_cdk import (
    aws_s3 as s3,
)
from aws_cdk import (
    aws_secretsmanager as secretsmanager,
)
from aws_cdk import (
    aws_sns as sns,
)
from aws_cdk import (
    aws_sns_subscriptions as sns_subscriptions,
)
from aws_cdk import (
    aws_stepfunctions as sfn,
)
from aws_cdk import (
    aws_stepfunctions_tasks as sfn_tasks,
)
from constructs import Construct

from stacks.operator_auth_layer import build_operator_auth_layer

LAMBDA_ROOT = Path(__file__).resolve().parents[1] / "lambdas"
DEFAULT_CLAIM_TIMEOUT_SECONDS = 900
DEFAULT_RACE_SECONDS = 900
DEFAULT_WARM_START_THRESHOLD_SECONDS = 60
DEFAULT_PROVISIONING_OVERHEAD_SECONDS = 90

# On-demand hourly rate for a g4dn.xlarge in us-east-1, the instance type
# our GPU compute environment uses. Sourced from two independent third-party
# pricing aggregators (instances.vantage.sh and a second cross-check) in
# September 2026, both agreeing on $0.526/hr; this was NOT read directly off
# AWS's own pricing page (its on-demand table did not come back from an
# automated fetch) and has not been confirmed against an AWS Cost Explorer
# bill. Treat this as a reasonable default, not an authoritative, current
# AWS-sourced figure -- override it with ``gpu_hourly_rate_usd`` context once
# a real invoice is available to check it against.
DEFAULT_GPU_HOURLY_RATE_USD = 0.526

# Flat modelled allowance per job for the DynamoDB/Lambda/S3/CloudFront
# activity every job causes regardless of who processes it (a handful of
# DynamoDB reads/writes, a few Lambda invocations, an S3 object, some
# CloudFront egress). This is a deliberately rough estimate, not a measured
# figure -- nobody has itemized actual per-job AWS costs for these services
# yet. Revisit once real billing data exists.
DEFAULT_PLATFORM_COST_PER_JOB_USD = 0.0005

DEFAULT_RATE_CARD_VERSION = "v1"

# Retention window (days) for completed/failed job records (via DynamoDB TTL
# on the jobs table's already-declared, previously-inert ``ttl`` attribute)
# and their generated audio (via an S3 lifecycle expiration rule on
# audio_bucket, using this exact same value -- see the single
# ``retention_days`` variable below).
#
# Defaults to 0 (DISABLED), deliberately, even though every clip and every
# job's full extracted narrated-page text is otherwise kept forever today
# (a real cost and privacy liability). This codebase's existing posture is
# conservative-by-default everywhere else: every DynamoDB table in this
# stack uses RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE, and audio_bucket is
# auto_delete_objects=False. Silently starting to delete operator data by
# default on every existing deployment that upgrades to this change would
# be a surprising and potentially harmful default, sprung on operators who
# never opted in. The mechanism is fully implemented and documented; an
# operator opts in explicitly via --context retention_days=N once they've
# made their own call on the tradeoff the story raises -- storage cost of
# keeping clips forever vs. the GPU cost of regenerating an expired one the
# next time a reader visits that page (see docs for the full writeup).
DEFAULT_RETENTION_DAYS = 0

# Hard limits on cloud compute. Each can be set by CDK context, but only
# inside the bounds below, so a deployment cannot switch a limit off.
DEFAULT_ATTEMPT_TIMEOUT_SECONDS = 1800
MIN_ATTEMPT_TIMEOUT_SECONDS = 60  # the smallest timeout AWS Batch accepts
MAX_ATTEMPT_TIMEOUT_SECONDS = 7200
DEFAULT_BATCH_RETRY_ATTEMPTS = 1
MAX_BATCH_RETRY_ATTEMPTS = 3
DEFAULT_MAX_CLOUD_ATTEMPTS = 3
MAX_CLOUD_ATTEMPTS_LIMIT = 10
DEFAULT_BATCH_MAX_VCPUS = 8
MAX_BATCH_MAX_VCPUS = 64
# The speech job definition asks Batch for this many vCPUs.
GPU_JOB_VCPUS = 2
# Everything that can cost money carries this tag, and the AWS Budget is
# scoped to it. It must be activated as a cost allocation tag in billing.
SPEND_TAG_KEY = "babulus:spend"
SPEND_TAG_VALUE = "cloud"
SPEND_BUDGET_TAG_FILTER = f"user:{SPEND_TAG_KEY}${SPEND_TAG_VALUE}"


def bounded_int_context(
    stack: Stack, name: str, default: int, minimum: int, maximum: int
) -> int:
    """Read an integer CDK context value that must stay inside its bounds.

    :raises ValueError: when the configured value is outside ``minimum`` to
        ``maximum``, so a deployment cannot disable a hard limit.
    """
    raw = stack.node.try_get_context(name)
    value = default if raw in (None, "") else int(raw)
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


class BackendStack(Stack):
    """Cloud backend for Babulus just-in-time TTS generation."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        claim_timeout_seconds = int(
            self.node.try_get_context("claim_timeout_seconds")
            or DEFAULT_CLAIM_TIMEOUT_SECONDS
        )
        race_seconds = int(
            self.node.try_get_context("race_seconds") or DEFAULT_RACE_SECONDS
        )

        # Rate card for the job cost estimate: two components (GPU cost,
        # accrued only for Batch jobs, and a flat platform allowance charged
        # on every job) plus a version tag stamped onto every costed job so
        # a later rate-card change doesn't retroactively appear to have
        # applied to historical jobs.
        gpu_hourly_rate_usd = float(
            self.node.try_get_context("gpu_hourly_rate_usd")
            or DEFAULT_GPU_HOURLY_RATE_USD
        )
        platform_cost_per_job_usd = float(
            self.node.try_get_context("platform_cost_per_job_usd")
            or DEFAULT_PLATFORM_COST_PER_JOB_USD
        )
        rate_card_version = str(
            self.node.try_get_context("rate_card_version") or DEFAULT_RATE_CARD_VERSION
        )

        # Single source of truth for both the jobs-table TTL and the audio
        # bucket's S3 lifecycle expiration -- see DEFAULT_RETENTION_DAYS
        # above. Both are threaded from this one variable so they can never
        # drift apart.
        retention_days = int(
            self.node.try_get_context("retention_days") or DEFAULT_RETENTION_DAYS
        )

        google_secret_arn = self.node.try_get_context("google_oauth_secret_arn")
        if google_secret_arn:
            google_secret = secretsmanager.Secret.from_secret_complete_arn(
                self,
                "GoogleOAuthSecret",
                google_secret_arn,
            )
        else:
            google_secret = secretsmanager.Secret(
                self,
                "GoogleOAuthSecret",
                description="Google OAuth client id/secret for Cognito IdP (placeholder)",
                secret_object_value={
                    "client_id": SecretValue.unsafe_plain_text("REPLACE_ME"),
                    "client_secret": SecretValue.unsafe_plain_text("REPLACE_ME"),
                },
            )

        jobs = dynamodb.Table(
            self,
            "BabulusJobs",
            partition_key=dynamodb.Attribute(
                name="content_hash",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
            time_to_live_attribute="ttl",
        )
        jobs.add_global_secondary_index(
            index_name="status-created_at-index",
            partition_key=dynamodb.Attribute(
                name="status",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="created_at",
                type=dynamodb.AttributeType.STRING,
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )
        # Correlates an AWS Batch "Job State Change" EventBridge event back
        # to its job record. claimed_by is written as f"batch:{jobId}" by
        # _claim_job (router) and independently by the Batch runner itself
        # (worker-image/src/runner.py), so it's unique per Batch job. This
        # is used instead of reading BABULUS_CONTENT_HASH off the event's
        # container environment overrides, since AWS does not document
        # whether that field reflects per-submission containerOverrides or
        # only the job definition's original (unresolved) environment.
        jobs.add_global_secondary_index(
            index_name="claimed_by-index",
            partition_key=dynamodb.Attribute(
                name="claimed_by",
                type=dynamodb.AttributeType.STRING,
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        sites = dynamodb.Table(
            self,
            "BabulusSites",
            partition_key=dynamodb.Attribute(
                name="site_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
        )
        sites.add_global_secondary_index(
            index_name="site_key-index",
            partition_key=dynamodb.Attribute(
                name="site_key",
                type=dynamodb.AttributeType.STRING,
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        alerts = dynamodb.Table(
            self,
            "BabulusAlerts",
            partition_key=dynamodb.Attribute(
                name="alert_key",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
            time_to_live_attribute="ttl",
        )

        # Daily cost rollups by site: partition key site_id, sort key date
        # (YYYY-MM-DD). This composite key -- not a single "site_id#date"
        # rollup_key string -- is what makes /admin/costs' per-site
        # date-range read a native DynamoDB Query (site_id = X AND date
        # BETWEEN from AND to) instead of assembling a range of exact
        # partition keys, which the Query API cannot do against a plain
        # partition key. The date-site_id-index GSI (partition date, sort
        # site_id) exists for the complementary "all sites" read: bounded by
        # the number of days requested rather than by table size or number
        # of sites (see _get_admin_costs in the router Lambda for the query
        # shapes this key schema enables).
        #
        # Deliberately NO time_to_live_attribute here, unlike every other
        # table in this stack: cost history must outlive the job records it
        # is derived from. A future job-retention story (not
        # yet implemented) will expire BabulusJobs rows via TTL; if rollups
        # also had a TTL, that retention pass would silently destroy the
        # accounting this story exists to provide. Rollups are retained
        # indefinitely by design.
        cost_rollups = dynamodb.Table(
            self,
            "BabulusCostRollups",
            partition_key=dynamodb.Attribute(
                name="site_id",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="date",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
        )
        cost_rollups.add_global_secondary_index(
            index_name="date-site_id-index",
            partition_key=dynamodb.Attribute(
                name="date",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="site_id",
                type=dynamodb.AttributeType.STRING,
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        # Per-TTS-backend running average of observed AWS Batch billed
        # seconds -- the counterfactual basis for "what would this local
        # job have cost if the Batch fallback had won the race instead".
        #
        # Partition key ONLY (tts_backend, a handful of distinct values
        # forever) -- no sort key. This is NOT shaped like BabulusCostRollups
        # (site_id, date): that table aggregates a growing time series meant
        # to be queried by date range. This table holds one row per TTS
        # backend, updated forever, with no date dimension at all -- the
        # average is all-time, not daily. Forcing it into the rollup table's
        # (site_id, date) key would either scatter one backend's samples
        # across many rows (breaking the "average" into meaningless partial
        # averages) or require a fake constant sort key, which is just this
        # table with extra steps.
        #
        # Only batch_billed_seconds_sum and batch_sample_count are stored;
        # the average itself is computed at read time (sum / count). This is
        # a deliberately simple running AVERAGE, not a true median -- an
        # exact streaming median needs a sorted structure or an approximate
        # percentile algorithm (t-digest, etc.) to maintain incrementally.
        # An average aggregates trivially via the same additive ADD pattern
        # already used for cost rollups (sum and count both increment with
        # plain ADD), and is a defensible-enough "typical" figure for a
        # counterfactual estimate. See router handler's avoided-cost
        # computation and batch_telemetry's backend-timing rollup for where
        # this trade-off is used and documented again in code.
        #
        # PAY_PER_REQUEST, RETAIN, no TTL: same reasoning as
        # BabulusCostRollups above -- this is a permanent running statistic,
        # not job-record-derived data subject to any future retention pass.
        backend_timing = dynamodb.Table(
            self,
            "BabulusBackendTiming",
            partition_key=dynamodb.Attribute(
                name="tts_backend",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
        )

        # Lifecycle expiration mirrors the jobs table's ttl retention window
        # exactly (same retention_days variable -- see its definition
        # above), so a job record and the audio clip it points to expire on
        # the same policy. Only added when retention is enabled: an empty
        # lifecycle_rules list (the default, retention_days == 0) leaves the
        # bucket with no expiration at all, rather than a disabled rule --
        # simpler and avoids depending on whether CDK/S3 tolerate a
        # zero-day expiration rule that's merely marked disabled.
        lifecycle_rules = (
            [
                s3.LifecycleRule(
                    enabled=True,
                    expiration=Duration.days(retention_days),
                )
            ]
            if retention_days > 0
            else []
        )
        audio_bucket = s3.Bucket(
            self,
            "BabulusAudio",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
            auto_delete_objects=False,
            lifecycle_rules=lifecycle_rules,
        )

        # Files are keyed by content hash and never change, so browsers and
        # the CDN may keep them for a year.
        immutable_cache = cloudfront.ResponseHeadersPolicy(
            self,
            "BabulusAudioImmutableCache",
            custom_headers_behavior=cloudfront.ResponseCustomHeadersBehavior(
                custom_headers=[
                    cloudfront.ResponseCustomHeader(
                        header="Cache-Control",
                        value="public, max-age=31536000, immutable",
                        override=True,
                    )
                ]
            ),
        )
        distribution = cloudfront.Distribution(
            self,
            "BabulusAudioCdn",
            default_behavior=cloudfront.BehaviorOptions(
                # CloudFront's origin access control: the bucket stays private
                # and only this distribution may read it. The helper adds a
                # whole-bucket read grant to any bucket it can edit. Handing
                # it a reference to the bucket that cannot be edited keeps
                # that grant out, and the scoped grant below replaces it.
                origin=origins.S3BucketOrigin.with_origin_access_control(
                    s3.Bucket.from_bucket_attributes(
                        self,
                        "BabulusAudioCdnOriginRef",
                        bucket_name=audio_bucket.bucket_name,
                        bucket_regional_domain_name=audio_bucket.bucket_regional_domain_name,
                    )
                ),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                response_headers_policy=immutable_cache,
            ),
            comment="Babulus audio CDN (permanent links issued by API)",
        )
        # The CDN may read only finished audio and video. The content store
        # (voice reference clips, video inputs) must never be reachable here.
        audio_bucket.add_to_resource_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject"],
                principals=[iam.ServicePrincipal("cloudfront.amazonaws.com")],
                resources=[
                    audio_bucket.arn_for_objects("audio/*"),
                    audio_bucket.arn_for_objects("video/*"),
                ],
                conditions={
                    "StringEquals": {
                        "AWS:SourceArn": self.format_arn(
                            service="cloudfront",
                            region="",
                            resource="distribution",
                            resource_name=distribution.distribution_id,
                        )
                    }
                },
            )
        )

        user_pool = cognito.UserPool(
            self,
            "BabulusUserPool",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            standard_attributes=cognito.StandardAttributes(
                email=cognito.StandardAttribute(required=True, mutable=True)
            ),
            removal_policy=RemovalPolicy.DESTROY,
        )

        cognito_domain_prefix = (
            self.node.try_get_context("cognito_domain_prefix")
            or "babulus-control-plane-auth"
        )
        user_pool.add_domain(
            "CognitoDomain",
            cognito_domain=cognito.CognitoDomainOptions(
                domain_prefix=cognito_domain_prefix,
            ),
        )

        google_idp = cognito.UserPoolIdentityProviderGoogle(
            self,
            "GoogleIdP",
            user_pool=user_pool,
            client_id=google_secret.secret_value_from_json("client_id").unsafe_unwrap(),
            client_secret_value=google_secret.secret_value_from_json("client_secret"),
            scopes=["openid", "email", "profile"],
            attribute_mapping=cognito.AttributeMapping(
                email=cognito.ProviderAttribute.GOOGLE_EMAIL,
                fullname=cognito.ProviderAttribute.GOOGLE_NAME,
            ),
        )

        # AWS IAM Identity Center or corporate SAML 2.0 Identity Provider
        saml_metadata_url = self.node.try_get_context("saml_metadata_url")
        saml_idp = None
        # Google only: leaving COGNITO out means no app client offers a
        # username and password, so signing in is always a Google account.
        supported_idps = [cognito.UserPoolClientIdentityProvider.GOOGLE]

        if saml_metadata_url:
            saml_idp = cognito.UserPoolIdentityProviderSaml(
                self,
                "IdentityCenterSamlIdP",
                user_pool=user_pool,
                name="IdentityCenter",
                metadata=cognito.UserPoolIdentityProviderSamlMetadata.url(
                    saml_metadata_url
                ),
                attribute_mapping=cognito.AttributeMapping(
                    email=cognito.ProviderAttribute.other("email"),
                    fullname=cognito.ProviderAttribute.other("name"),
                ),
            )
            supported_idps.append(
                cognito.UserPoolClientIdentityProvider.custom("IdentityCenter")
            )

        user_pool_client = cognito.UserPoolClient(
            self,
            "BabulusCliClient",
            user_pool=user_pool,
            generate_secret=False,
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.days(30),
            refresh_token_rotation_grace_period=Duration.seconds(30),
            enable_token_revocation=True,
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[
                    cognito.OAuthScope.OPENID,
                    cognito.OAuthScope.EMAIL,
                    cognito.OAuthScope.PROFILE,
                ],
                callback_urls=[
                    "http://127.0.0.1/callback",
                    "http://localhost/callback",
                    "http://localhost:8080/callback",
                    "http://127.0.0.1:8080/callback",
                ],
            ),
            supported_identity_providers=supported_idps,
            auth_flows=cognito.AuthFlow(
                user_srp=True,
            ),
        )
        user_pool_client.node.add_dependency(google_idp)
        if saml_idp:
            user_pool_client.node.add_dependency(saml_idp)

        web_console_client = cognito.UserPoolClient(
            self,
            "BabulusWebConsoleClient",
            user_pool=user_pool,
            generate_secret=False,
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.days(30),
            refresh_token_rotation_grace_period=Duration.seconds(30),
            enable_token_revocation=True,
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[
                    cognito.OAuthScope.OPENID,
                    cognito.OAuthScope.EMAIL,
                    cognito.OAuthScope.PROFILE,
                ],
                callback_urls=[
                    "http://localhost:3000/callback",
                    "http://localhost:3000",
                    "http://localhost:3001/callback",
                    "http://localhost:3001",
                    "https://console.aurit.us/callback",
                    "https://console.aurit.us",
                    "https://aurit.us/console/callback",
                ],
                logout_urls=[
                    "http://localhost:3000/login",
                    "http://localhost:3001/login",
                    "https://console.aurit.us/login",
                    "https://aurit.us/console/login",
                ],
            ),
            supported_identity_providers=supported_idps,
            auth_flows=cognito.AuthFlow(
                user_srp=True,
            ),
        )
        web_console_client.node.add_dependency(google_idp)
        if saml_idp:
            web_console_client.node.add_dependency(saml_idp)

        operator_auth_layer = build_operator_auth_layer(self)
        operator_client_ids = ",".join(
            [
                user_pool_client.user_pool_client_id,
                web_console_client.user_pool_client_id,
            ]
        )

        router_fn = lambda_.Function(
            self,
            "RouterFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "router")),
            layers=[operator_auth_layer],
            timeout=Duration.seconds(30),
            memory_size=512,
            environment={
                "JOBS_TABLE": jobs.table_name,
                "SITES_TABLE": sites.table_name,
                "AUDIO_BUCKET": audio_bucket.bucket_name,
                "CLOUDFRONT_DOMAIN": distribution.distribution_domain_name,
                "FALLBACK_SECONDS": str(claim_timeout_seconds),
                "DAILY_SITE_QUOTA": str(
                    self.node.try_get_context("daily_site_quota") or 100
                ),
                "USER_POOL_ID": user_pool.user_pool_id,
                "ALLOWED_CLIENT_IDS": operator_client_ids,
                "SES_FROM_ADDRESS": str(
                    self.node.try_get_context("alert_from_address")
                    or "babulus@example.com"
                ),
                "ALERTS_TABLE": alerts.table_name,
                "GPU_HOURLY_RATE_USD": str(gpu_hourly_rate_usd),
                "PLATFORM_COST_PER_JOB_USD": str(platform_cost_per_job_usd),
                "RATE_CARD_VERSION": rate_card_version,
                "COST_ROLLUPS_TABLE": cost_rollups.table_name,
                "COST_ROLLUPS_DATE_INDEX": "date-site_id-index",
                "BACKEND_TIMING_TABLE": backend_timing.table_name,
                "RETENTION_DAYS": str(retention_days),
            },
        )
        jobs.grant_read_write_data(router_fn)
        sites.grant_read_write_data(router_fn)
        alerts.grant_read_write_data(router_fn)
        cost_rollups.grant_read_write_data(router_fn)
        backend_timing.grant_read_data(router_fn)
        audio_bucket.grant_read_write(router_fn)
        user_pool.grant(
            router_fn,
            "cognito-idp:AdminGetUser",
        )
        router_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ses:SendEmail", "ses:SendRawEmail"],
                resources=["*"],
            )
        )
        router_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["batch:DescribeJobQueues", "batch:UpdateJobQueue"],
                resources=["*"],
            )
        )

        authorizer_fn = lambda_.Function(
            self,
            "AuthorizerFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "authorizer")),
            layers=[operator_auth_layer],
            timeout=Duration.seconds(10),
            environment={
                "USER_POOL_ID": user_pool.user_pool_id,
                "ALLOWED_CLIENT_IDS": operator_client_ids,
            },
        )

        http_api = apigwv2.HttpApi(
            self,
            "BabulusApi",
            api_name="babulus-api",
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_headers=[
                    "Authorization",
                    "Content-Type",
                    "X-Babulus-Site-Key",
                    "Origin",
                ],
                allow_methods=[
                    apigwv2.CorsHttpMethod.GET,
                    apigwv2.CorsHttpMethod.POST,
                    apigwv2.CorsHttpMethod.PUT,
                    apigwv2.CorsHttpMethod.PATCH,
                    apigwv2.CorsHttpMethod.DELETE,
                    apigwv2.CorsHttpMethod.OPTIONS,
                ],
                allow_origins=["*"],
                max_age=Duration.days(1),
            ),
        )

        router_integration = apigwv2_integrations.HttpLambdaIntegration(
            "RouterIntegration",
            router_fn,
        )

        lambda_authorizer = apigwv2_auth.HttpLambdaAuthorizer(
            "OperatorAuthorizer",
            authorizer_fn,
            authorizer_name="BabulusOperatorAuthorizer",
            identity_source=["$request.header.Authorization"],
            response_types=[apigwv2_auth.HttpLambdaResponseType.SIMPLE],
        )

        for method, path in [
            (apigwv2.HttpMethod.POST, "/jobs"),
            (apigwv2.HttpMethod.GET, "/jobs/{hash}"),
            (apigwv2.HttpMethod.POST, "/jobs/{hash}/redeem"),
            (apigwv2.HttpMethod.PUT, "/jobs/{hash}/claim"),
            (apigwv2.HttpMethod.PUT, "/jobs/{hash}/done"),
            (apigwv2.HttpMethod.PUT, "/jobs/{hash}/failed"),
            (apigwv2.HttpMethod.POST, "/jobs/{hash}/presign-upload"),
            (apigwv2.HttpMethod.POST, "/alerts/session"),
        ]:
            http_api.add_routes(
                path=path,
                methods=[method],
                integration=router_integration,
            )

        for method, path in [
            (apigwv2.HttpMethod.GET, "/jobs/claimable"),
            (apigwv2.HttpMethod.GET, "/jobs/{hash}/input"),
            (apigwv2.HttpMethod.POST, "/store/{sha256}/presign-upload"),
            (apigwv2.HttpMethod.GET, "/store/{sha256}"),
            (apigwv2.HttpMethod.POST, "/voices/{voice_id}/publish"),
            (apigwv2.HttpMethod.GET, "/admin/overview"),
            (apigwv2.HttpMethod.GET, "/admin/costs"),
            (apigwv2.HttpMethod.GET, "/admin/jobs"),
            (apigwv2.HttpMethod.GET, "/admin/jobs/{hash}"),
            (apigwv2.HttpMethod.DELETE, "/admin/jobs/{hash}"),
            (apigwv2.HttpMethod.POST, "/admin/jobs/{hash}/regenerate"),
            (apigwv2.HttpMethod.POST, "/admin/jobs/{hash}/retry"),
            (apigwv2.HttpMethod.POST, "/admin/jobs/bulk-delete"),
            (apigwv2.HttpMethod.POST, "/admin/queue/toggle"),
        ]:
            http_api.add_routes(
                path=path,
                methods=[method],
                integration=router_integration,
                authorizer=lambda_authorizer,
            )

        for method, path in [
            (apigwv2.HttpMethod.POST, "/sites"),
            (apigwv2.HttpMethod.GET, "/sites"),
            (apigwv2.HttpMethod.PATCH, "/sites/{id}"),
            (apigwv2.HttpMethod.DELETE, "/sites/{id}"),
        ]:
            http_api.add_routes(
                path=path,
                methods=[method],
                integration=router_integration,
                authorizer=lambda_authorizer,
            )

        worker_repo = ecr.Repository(
            self,
            "WorkerImageRepo",
            repository_name="babulus-worker",
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
            # Each worker image is several GB and costs storage every day it
            # stays. The Batch job definition pulls :latest, which is always
            # the newest push, so only the newest few are kept.
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep the 5 newest worker images",
                    max_image_count=5,
                )
            ],
        )
        worker_image_tag = self.node.try_get_context("worker_image_tag") or "latest"
        worker_image_uri = f"{worker_repo.repository_uri}:{worker_image_tag}"

        attempt_timeout_seconds = bounded_int_context(
            self,
            "batch_attempt_timeout_seconds",
            DEFAULT_ATTEMPT_TIMEOUT_SECONDS,
            MIN_ATTEMPT_TIMEOUT_SECONDS,
            MAX_ATTEMPT_TIMEOUT_SECONDS,
        )
        batch_retry_attempts = bounded_int_context(
            self,
            "batch_retry_attempts",
            DEFAULT_BATCH_RETRY_ATTEMPTS,
            1,
            MAX_BATCH_RETRY_ATTEMPTS,
        )
        max_cloud_attempts = bounded_int_context(
            self,
            "max_cloud_attempts",
            DEFAULT_MAX_CLOUD_ATTEMPTS,
            1,
            MAX_CLOUD_ATTEMPTS_LIMIT,
        )
        gpu_max_vcpus = bounded_int_context(
            self, "batch_gpu_max_vcpus", DEFAULT_BATCH_MAX_VCPUS, 1, MAX_BATCH_MAX_VCPUS
        )
        cpu_max_vcpus = bounded_int_context(
            self, "batch_cpu_max_vcpus", DEFAULT_BATCH_MAX_VCPUS, 1, MAX_BATCH_MAX_VCPUS
        )
        spend_tags = {SPEND_TAG_KEY: SPEND_TAG_VALUE}

        vpc = ec2.Vpc(
            self,
            "BabulusVpc",
            max_azs=2,
            nat_gateways=0,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=18,
                ),
            ],
        )
        batch_sg = ec2.SecurityGroup(self, "BatchSg", vpc=vpc, allow_all_outbound=True)
        instance_profile = self._batch_instance_profile()

        batch_launch_template = ec2.LaunchTemplate(
            self,
            "BatchGpuLaunchTemplate",
            block_devices=[
                ec2.BlockDevice(
                    device_name="/dev/xvda",
                    volume=ec2.BlockDeviceVolume.ebs(
                        100,
                        volume_type=ec2.EbsDeviceVolumeType.GP3,
                    ),
                )
            ],
        )

        compute_env = batch.CfnComputeEnvironment(
            self,
            "GpuComputeEnv",
            type="MANAGED",
            compute_resources=batch.CfnComputeEnvironment.ComputeResourcesProperty(
                type="EC2",
                maxv_cpus=gpu_max_vcpus,
                minv_cpus=0,
                desiredv_cpus=0,
                tags=spend_tags,
                instance_types=["g4dn.xlarge"],
                allocation_strategy="BEST_FIT_PROGRESSIVE",
                subnets=[subnet.subnet_id for subnet in vpc.public_subnets],
                security_group_ids=[batch_sg.security_group_id],
                instance_role=instance_profile.attr_arn,
                launch_template=batch.CfnComputeEnvironment.LaunchTemplateSpecificationProperty(
                    launch_template_id=batch_launch_template.launch_template_id,
                    version="$Latest",
                ),
            ),
            tags=spend_tags,
        )

        # CPU capacity for video jobs, beside the GPU capacity for speech.
        # Both scale to zero (minv_cpus=0) and are capped by maxv_cpus. No
        # job definition targets this queue until the video worker image
        # exists, so nothing can run on it yet.
        cpu_compute_env = batch.CfnComputeEnvironment(
            self,
            "CpuComputeEnv",
            type="MANAGED",
            compute_resources=batch.CfnComputeEnvironment.ComputeResourcesProperty(
                type="EC2",
                maxv_cpus=cpu_max_vcpus,
                minv_cpus=0,
                desiredv_cpus=0,
                tags=spend_tags,
                instance_types=["c6i.xlarge"],
                allocation_strategy="BEST_FIT_PROGRESSIVE",
                subnets=[subnet.subnet_id for subnet in vpc.public_subnets],
                security_group_ids=[batch_sg.security_group_id],
                instance_role=instance_profile.attr_arn,
                launch_template=batch.CfnComputeEnvironment.LaunchTemplateSpecificationProperty(
                    launch_template_id=batch_launch_template.launch_template_id,
                    version="$Latest",
                ),
            ),
            tags=spend_tags,
        )
        cpu_job_queue_name = "babulus-cpu"
        batch.CfnJobQueue(
            self,
            "BabulusCpuJobQueue",
            job_queue_name=cpu_job_queue_name,
            priority=1,
            compute_environment_order=[
                batch.CfnJobQueue.ComputeEnvironmentOrderProperty(
                    order=1,
                    compute_environment=cpu_compute_env.ref,
                )
            ],
            state="ENABLED",
            tags=spend_tags,
        )

        job_queue_name = "babulus-gpu"
        batch.CfnJobQueue(
            self,
            "BabulusJobQueueV2",
            job_queue_name=job_queue_name,
            priority=2,
            compute_environment_order=[
                batch.CfnJobQueue.ComputeEnvironmentOrderProperty(
                    order=1,
                    compute_environment=compute_env.ref,
                )
            ],
            state="ENABLED",
            tags=spend_tags,
        )
        job_queue_arn = Stack.of(self).format_arn(
            service="batch",
            resource="job-queue",
            resource_name=job_queue_name,
        )

        job_role = iam.Role(
            self,
            "BatchJobRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
        )
        jobs.grant_read_write_data(job_role)
        audio_bucket.grant_read_write(job_role)

        job_def = batch.CfnJobDefinition(
            self,
            "BabulusGpuJobDef",
            type="container",
            platform_capabilities=["EC2"],
            # Every job definition carries an attempt timeout, so a hung job
            # stops at it, and a bounded retry count.
            timeout=batch.CfnJobDefinition.TimeoutProperty(
                attempt_duration_seconds=attempt_timeout_seconds
            ),
            retry_strategy=batch.CfnJobDefinition.RetryStrategyProperty(
                attempts=batch_retry_attempts
            ),
            tags=spend_tags,
            container_properties=batch.CfnJobDefinition.ContainerPropertiesProperty(
                image=worker_image_uri,
                resource_requirements=[
                    batch.CfnJobDefinition.ResourceRequirementProperty(
                        type="VCPU",
                        value=str(GPU_JOB_VCPUS),
                    ),
                    batch.CfnJobDefinition.ResourceRequirementProperty(
                        type="MEMORY",
                        value="12288",
                    ),
                    batch.CfnJobDefinition.ResourceRequirementProperty(
                        type="GPU",
                        value="1",
                    ),
                ],
                job_role_arn=job_role.role_arn,
                environment=[
                    batch.CfnJobDefinition.EnvironmentProperty(
                        name="BABULUS_API_ENDPOINT",
                        value=http_api.api_endpoint or "",
                    ),
                    batch.CfnJobDefinition.EnvironmentProperty(
                        name="BABULUS_JOBS_TABLE",
                        value=jobs.table_name,
                    ),
                    batch.CfnJobDefinition.EnvironmentProperty(
                        name="BABULUS_TTS_BACKEND",
                        value="kokoro",
                    ),
                ],
                log_configuration=batch.CfnJobDefinition.LogConfigurationProperty(
                    log_driver="awslogs"
                ),
            ),
        )

        wait_race = sfn.Wait(
            self,
            "WaitForLocalWorkerRace",
            time=sfn.WaitTime.duration(Duration.seconds(race_seconds)),
        )

        # The gate is the only road to the queue. It performs one
        # conditional write that succeeds only when no live claim exists and
        # this timer's attempt is still the job's current one; the state
        # machine submits to Batch only on its "submit" answer.
        spend_guards_layer = lambda_.LayerVersion(
            self,
            "SpendGuardsLayer",
            layer_version_name="BabulusControlPlane-SpendGuards",
            description="Prospectus quota client and the global spending ceiling",
            compatible_runtimes=[lambda_.Runtime.PYTHON_3_11],
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "spend_guards_layer")),
        )
        # The global real-money ceiling lives in its own table, separate from
        # Prospectus. Its amounts never appear on job records.
        spend_ceiling = dynamodb.Table(
            self,
            "SpendCeiling",
            partition_key=dynamodb.Attribute(
                name="ledger_key", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN_ON_UPDATE_OR_DELETE,
        )

        # Deployment settings for the guards. Nothing here has a default in
        # the repository: a setting left out leaves the guard unconfigured,
        # and the gate then starts no compute.
        guard_settings = {
            "prospectus_quota_endpoint": "PROSPECTUS_QUOTA_ENDPOINT",
            "spend_ceiling_per_attempt": "SPEND_CEILING_PER_ATTEMPT",
            "spend_ceiling_per_day": "SPEND_CEILING_PER_DAY",
            "spend_ceiling_per_month": "SPEND_CEILING_PER_MONTH",
            "spend_estimate_rate_per_vcpu_second": (
                "SPEND_ESTIMATE_RATE_PER_VCPU_SECOND"
            ),
        }
        guard_env: dict[str, str] = {}
        for context_key, env_name in guard_settings.items():
            value = self.node.try_get_context(context_key)
            if value not in (None, ""):
                guard_env[env_name] = str(value)
        budget_limit = self.node.try_get_context("spend_budget_daily_limit")
        budget_alert_email = self.node.try_get_context("budget_alert_email")
        budget_configured = bool(budget_limit) and bool(budget_alert_email)
        if budget_configured:
            guard_env["BUDGET_GUARD_CONFIGURED"] = "1"
        guard_env.update(
            {
                "JOB_VCPUS": str(GPU_JOB_VCPUS),
                "ATTEMPT_TIMEOUT_SECONDS": str(attempt_timeout_seconds),
                "BATCH_RETRY_ATTEMPTS": str(batch_retry_attempts),
                "MAX_CLOUD_ATTEMPTS": str(max_cloud_attempts),
                "SPEND_CEILING_TABLE": spend_ceiling.table_name,
            }
        )

        gate_role = iam.Role(
            self,
            "FallbackGateRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSLambdaBasicExecutionRole"
                )
            ],
        )
        finish_role = iam.Role(
            self,
            "QuotaFinishRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSLambdaBasicExecutionRole"
                )
            ],
        )
        # The one role registered with Prospectus. Only the gate and the
        # finisher can assume it, and it can do nothing but POST to the quota
        # routes of the configured Prospectus API.
        quota_caller_role = iam.Role(
            self,
            "ProspectusQuotaCallerRole",
            assumed_by=iam.CompositePrincipal(
                iam.ArnPrincipal(gate_role.role_arn),
                iam.ArnPrincipal(finish_role.role_arn),
            ),
            max_session_duration=Duration.hours(1),
        )
        quota_endpoint = guard_env.get("PROSPECTUS_QUOTA_ENDPOINT", "")
        endpoint_match = re.match(
            r"^https://([a-z0-9]+)\.execute-api\.([a-z0-9-]+)\.amazonaws\.com/"
            r"([A-Za-z0-9_-]+)/?$",
            quota_endpoint,
        )
        if endpoint_match:
            api_id, api_region, api_stage = endpoint_match.groups()
            quota_caller_role.add_to_policy(
                iam.PolicyStatement(
                    actions=["execute-api:Invoke"],
                    resources=[
                        f"arn:aws:execute-api:{api_region}:*:{api_id}/{api_stage}"
                        "/POST/v1/quota/accounts/*"
                    ],
                )
            )
        for caller_role in (gate_role, finish_role):
            caller_role.add_to_policy(
                iam.PolicyStatement(
                    actions=["sts:AssumeRole"],
                    resources=[quota_caller_role.role_arn],
                )
            )
        guard_env["PROSPECTUS_CALLER_ROLE_ARN"] = quota_caller_role.role_arn

        fallback_gate_fn = lambda_.Function(
            self,
            "FallbackGateFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "fallback_gate")),
            layers=[spend_guards_layer],
            role=gate_role,
            timeout=Duration.seconds(30),
            environment={
                **guard_env,
                "JOBS_TABLE": jobs.table_name,
                "SITES_TABLE": sites.table_name,
                "BATCH_JOB_QUEUE_NAME": job_queue_name,
            },
        )
        jobs.grant_read_write_data(fallback_gate_fn)
        sites.grant_read_data(fallback_gate_fn)
        spend_ceiling.grant_read_write_data(fallback_gate_fn)
        gate_role.add_to_policy(
            iam.PolicyStatement(
                # DescribeJobQueues has no resource-level permissions.
                actions=["batch:DescribeJobQueues"],
                resources=["*"],
            )
        )

        # Settles the reservation from what ran, or releases it when nothing
        # did, and frees the ceiling slot. Runs when a cloud job ends and when
        # the timer's Batch submission is refused.
        quota_finish_fn = lambda_.Function(
            self,
            "QuotaFinishFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "quota_finish")),
            layers=[spend_guards_layer],
            role=finish_role,
            timeout=Duration.seconds(60),
            environment={**guard_env, "JOBS_TABLE": jobs.table_name},
        )
        jobs.grant_read_write_data(quota_finish_fn)
        spend_ceiling.grant_read_write_data(quota_finish_fn)
        events.Rule(
            self,
            "QuotaFinishRule",
            event_pattern=events.EventPattern(
                source=["aws.batch"],
                detail_type=["Batch Job State Change"],
                detail={
                    "status": ["SUCCEEDED", "FAILED"],
                    "jobQueue": [job_queue_arn],
                },
            ),
            targets=[targets.LambdaFunction(quota_finish_fn)],
        )

        reserve_fallback = sfn_tasks.LambdaInvoke(
            self,
            "ReserveFallback",
            lambda_function=fallback_gate_fn,
            payload=sfn.TaskInput.from_object(
                {
                    "content_hash": sfn.JsonPath.string_at("$.content_hash"),
                    "job_token": sfn.JsonPath.string_at("$.job_token"),
                    "claim_seconds": claim_timeout_seconds,
                }
            ),
            payload_response_only=True,
            result_path="$.gate",
        )

        wait_live_claim = sfn.Wait(
            self,
            "WaitForLiveClaim",
            time=sfn.WaitTime.seconds_path("$.gate.wait_seconds"),
        )

        submit_batch = sfn_tasks.BatchSubmitJob(
            self,
            "SubmitGpuJob",
            job_name=sfn.JsonPath.format(
                "babulus-{}",
                sfn.JsonPath.string_at("$.content_hash"),
            ),
            job_definition_arn=job_def.ref,
            job_queue_arn=job_queue_arn,
            container_overrides=sfn_tasks.BatchContainerOverrides(
                environment={
                    "BABULUS_CONTENT_HASH": sfn.JsonPath.string_at("$.content_hash"),
                    "BABULUS_JOB_TOKEN": sfn.JsonPath.string_at("$.job_token"),
                    "BABULUS_TTS_BACKEND": sfn.JsonPath.string_at("$.tts_backend"),
                    "BABULUS_CLAIM_TOKEN": sfn.JsonPath.string_at("$.gate.claim_token"),
                }
            ),
            result_path="$.batch",
        )

        batch_submit_failed = sfn.Fail(
            self,
            "BatchFallbackFailed",
            error="BatchFallbackFailed",
            cause="AWS Batch did not run the GPU job; the job was marked failed.",
        )
        gate_failed = sfn.Fail(
            self,
            "FallbackGateFailed",
            error="FallbackGateFailed",
            cause="The fallback gate could not decide; no compute was started.",
        )
        # Releasing a failed submission is fenced by the gate's token, so it
        # can only fail the attempt the gate reserved and never a job that a
        # local worker has since taken.
        mark_job_failed_on_submit_error = sfn_tasks.DynamoUpdateItem(
            self,
            "MarkJobFailedOnSubmitError",
            table=jobs,
            key={
                "content_hash": sfn_tasks.DynamoAttributeValue.from_string(
                    sfn.JsonPath.string_at("$.content_hash")
                )
            },
            update_expression=(
                "SET #status = :failed, error_message = :reason, "
                "failed_at = :failed_at, updated_at = :failed_at "
                "REMOVE claim_token, claim_deadline"
            ),
            condition_expression="claim_token = :claim_token",
            expression_attribute_names={"#status": "status"},
            expression_attribute_values={
                ":failed": sfn_tasks.DynamoAttributeValue.from_string("failed"),
                ":claim_token": sfn_tasks.DynamoAttributeValue.from_string(
                    sfn.JsonPath.string_at("$.gate.claim_token")
                ),
                ":reason": sfn_tasks.DynamoAttributeValue.from_string(
                    "batch_fallback_failed"
                ),
                ":failed_at": sfn_tasks.DynamoAttributeValue.from_string(
                    sfn.JsonPath.string_at("$$.State.EnteredTime")
                ),
            },
            result_path=sfn.JsonPath.DISCARD,
        )
        mark_job_failed_on_submit_error.add_catch(
            batch_submit_failed, errors=["States.ALL"]
        )
        mark_job_failed_on_submit_error.next(batch_submit_failed)
        # Nothing ran, so the reservation and the ceiling slot go back first
        # (the fence below clears the claim token this step matches on). If
        # giving them back fails, the job is still failed; the reservation
        # then expires by itself.
        release_quota = sfn_tasks.LambdaInvoke(
            self,
            "ReleaseQuotaOnSubmitError",
            lambda_function=quota_finish_fn,
            payload=sfn.TaskInput.from_object(
                {
                    "action": "release",
                    "content_hash": sfn.JsonPath.string_at("$.content_hash"),
                    "claim_token": sfn.JsonPath.string_at("$.gate.claim_token"),
                }
            ),
            payload_response_only=True,
            result_path=sfn.JsonPath.DISCARD,
        )
        release_quota.add_catch(
            mark_job_failed_on_submit_error,
            errors=["States.ALL"],
            result_path=sfn.JsonPath.DISCARD,
        )
        release_quota.next(mark_job_failed_on_submit_error)
        submit_batch.add_catch(
            release_quota,
            errors=["States.ALL"],
            result_path="$.submit_error",
        )

        fallback_not_needed = sfn.Succeed(self, "FallbackNotNeeded")

        gate_decision = sfn.Choice(self, "GateDecision")
        gate_decision.when(
            sfn.Condition.string_equals("$.gate.decision", "submit"),
            submit_batch,
        ).when(
            sfn.Condition.string_equals("$.gate.decision", "wait"),
            wait_live_claim,
        ).otherwise(
            fallback_not_needed
        )

        reserve_fallback.add_catch(gate_failed, errors=["States.ALL"])
        reserve_fallback.next(gate_decision)
        wait_live_claim.next(reserve_fallback)

        definition = wait_race.next(reserve_fallback)

        fallback = sfn.StateMachine(
            self,
            "BabulusFallback",
            definition_body=sfn.DefinitionBody.from_chainable(definition),
            timeout=Duration.hours(2),
            logs=sfn.LogOptions(
                destination=logs.LogGroup(
                    self,
                    "FallbackLogs",
                    retention=logs.RetentionDays.ONE_MONTH,
                    removal_policy=RemovalPolicy.DESTROY,
                ),
                level=sfn.LogLevel.ERROR,
            ),
        )
        router_fn.add_environment(
            "FALLBACK_STATE_MACHINE_ARN",
            fallback.state_machine_arn,
        )
        router_fn.add_environment("BATCH_JOB_QUEUE_NAME", job_queue_name)
        fallback.grant_start_execution(router_fn)

        budget_topic = sns.Topic(self, "BabulusBudgetTopic")

        # A fallback timer that fails or times out can strand a reserved job,
        # so either one raises an alarm that someone sees.
        timer_problems = cloudwatch.MathExpression(
            expression="failed + timed_out",
            using_metrics={
                "failed": fallback.metric_failed(period=Duration.minutes(5)),
                "timed_out": fallback.metric_timed_out(period=Duration.minutes(5)),
            },
            period=Duration.minutes(5),
        )
        timer_alarm = cloudwatch.Alarm(
            self,
            "FallbackTimerFailedAlarm",
            alarm_description=(
                "A fallback timer execution failed or timed out; a job may be "
                "waiting on a claim nobody holds."
            ),
            metric=timer_problems,
            threshold=1,
            evaluation_periods=1,
            comparison_operator=cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
            treat_missing_data=cloudwatch.TreatMissingData.NOT_BREACHING,
        )
        timer_alarm.add_alarm_action(cloudwatch_actions.SnsAction(budget_topic))
        budget_guard_fn = lambda_.Function(
            self,
            "BudgetGuardFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "budget_guard")),
            timeout=Duration.seconds(30),
            environment={
                "BATCH_JOB_QUEUE_ARN": job_queue_arn,
                "BATCH_JOB_QUEUE_NAME": job_queue_name,
                "BATCH_JOB_QUEUE_NAMES": f"{job_queue_name},{cpu_job_queue_name}",
            },
        )
        budget_guard_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["batch:UpdateJobQueue", "batch:DescribeJobQueues"],
                resources=["*"],
            )
        )

        budget_topic.grant_publish(iam.ServicePrincipal("budgets.amazonaws.com"))
        budget_topic.add_subscription(
            sns_subscriptions.LambdaSubscription(budget_guard_fn)
        )

        events.Rule(
            self,
            "BudgetAlarmRule",
            event_pattern=events.EventPattern(source=["aws.budgets"]),
            targets=[targets.LambdaFunction(budget_guard_fn)],
        )

        warm_start_threshold_seconds = int(
            self.node.try_get_context("warm_start_threshold_seconds")
            or DEFAULT_WARM_START_THRESHOLD_SECONDS
        )
        provisioning_overhead_seconds = int(
            self.node.try_get_context("provisioning_overhead_seconds")
            or DEFAULT_PROVISIONING_OVERHEAD_SECONDS
        )
        batch_telemetry_fn = lambda_.Function(
            self,
            "BatchTelemetryFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "batch_telemetry")),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "JOBS_TABLE": jobs.table_name,
                "CLAIMED_BY_INDEX": "claimed_by-index",
                "WARM_START_THRESHOLD_SECONDS": str(warm_start_threshold_seconds),
                "PROVISIONING_OVERHEAD_SECONDS": str(provisioning_overhead_seconds),
                "GPU_HOURLY_RATE_USD": str(gpu_hourly_rate_usd),
                "RATE_CARD_VERSION": rate_card_version,
                "COST_ROLLUPS_TABLE": cost_rollups.table_name,
                "BACKEND_TIMING_TABLE": backend_timing.table_name,
            },
        )
        jobs.grant_read_write_data(batch_telemetry_fn)
        cost_rollups.grant_read_write_data(batch_telemetry_fn)
        backend_timing.grant_read_write_data(batch_telemetry_fn)

        events.Rule(
            self,
            "BatchTelemetryRule",
            event_pattern=events.EventPattern(
                source=["aws.batch"],
                detail_type=["Batch Job State Change"],
                detail={
                    "status": ["SUCCEEDED", "FAILED"],
                    "jobQueue": [job_queue_arn],
                },
            ),
            targets=[targets.LambdaFunction(batch_telemetry_fn)],
        )

        variance_threshold_percent = float(
            self.node.try_get_context("variance_threshold_percent") or 20
        )
        reconciliation_lookback_days = int(
            self.node.try_get_context("reconciliation_lookback_days") or 7
        )
        cost_reconciliation_fn = lambda_.Function(
            self,
            "CostReconciliationFn",
            runtime=lambda_.Runtime.PYTHON_3_11,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_ROOT / "cost_reconciliation")),
            timeout=Duration.seconds(60),
            memory_size=256,
            environment={
                "COST_ROLLUPS_TABLE": cost_rollups.table_name,
                "COST_ROLLUPS_DATE_INDEX": "date-site_id-index",
                "variance_threshold_percent": str(variance_threshold_percent),
                "RECONCILIATION_LOOKBACK_DAYS": str(reconciliation_lookback_days),
            },
        )
        cost_rollups.grant_read_write_data(cost_reconciliation_fn)
        cost_reconciliation_fn.add_to_role_policy(
            iam.PolicyStatement(
                # ce:GetCostAndUsage has no resource-level permissions --
                # AWS Cost Explorer's IAM actions only support "*" as the
                # resource (there is no ARN format for a Cost Explorer
                # query or report to scope this to). This mirrors the
                # budget_guard_fn role's batch:UpdateJobQueue/
                # DescribeJobQueues grant above, which uses resources=["*"]
                # for the same reason -- some AWS APIs simply don't offer
                # finer-grained resource ARNs.
                actions=["ce:GetCostAndUsage"],
                resources=["*"],
            )
        )

        events.Rule(
            self,
            "CostReconciliationSchedule",
            # Once daily at 06:00 UTC: comfortably after AWS Cost Explorer
            # typically finishes updating a closed day's data (AWS
            # generally refreshes Cost Explorer data at least once every
            # 24 hours, usually earlier in the day), and outside the
            # 00:00-02:00 UTC window other scheduled AWS billing/budget
            # processes commonly run in, to reduce any chance of
            # contending with them.
            schedule=events.Schedule.cron(minute="0", hour="6"),
            targets=[targets.LambdaFunction(cost_reconciliation_fn)],
        )

        # The budget covers only what carries the spend tag, so a breach
        # here cannot be caused by, or stop, anything else in the account.
        # It disables every Batch queue through the budget topic. It is
        # created only when both its limit and its alert address are
        # configured; without them the gate treats the budget guard as
        # missing and starts no compute.
        if budget_configured:
            budgets.CfnBudget(
                self,
                "CloudSpendBudget",
                budget=budgets.CfnBudget.BudgetDataProperty(
                    budget_type="COST",
                    time_unit="DAILY",
                    budget_limit=budgets.CfnBudget.SpendProperty(
                        amount=float(budget_limit),
                        unit="USD",
                    ),
                    budget_name="BabulusCloudSpendBudget",
                    cost_filters={"TagKeyValue": [SPEND_BUDGET_TAG_FILTER]},
                ),
                notifications_with_subscribers=[
                    budgets.CfnBudget.NotificationWithSubscribersProperty(
                        notification=budgets.CfnBudget.NotificationProperty(
                            comparison_operator="GREATER_THAN",
                            notification_type="ACTUAL",
                            threshold=100,
                            threshold_type="PERCENTAGE",
                        ),
                        subscribers=[
                            budgets.CfnBudget.SubscriberProperty(
                                address=budget_topic.topic_arn,
                                subscription_type="SNS",
                            ),
                            budgets.CfnBudget.SubscriberProperty(
                                address=str(budget_alert_email),
                                subscription_type="EMAIL",
                            ),
                        ],
                    )
                ],
            )

        CfnOutput(self, "ApiUrl", value=http_api.api_endpoint or "")
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=user_pool_client.user_pool_client_id)
        CfnOutput(
            self, "WebConsoleClientId", value=web_console_client.user_pool_client_id
        )
        CfnOutput(self, "JobsTableName", value=jobs.table_name)
        CfnOutput(self, "SitesTableName", value=sites.table_name)
        CfnOutput(self, "AudioBucketName", value=audio_bucket.bucket_name)
        CfnOutput(self, "CloudFrontDomain", value=distribution.distribution_domain_name)
        CfnOutput(self, "BatchQueueArn", value=job_queue_arn)
        CfnOutput(
            self,
            "ProspectusQuotaCallerRoleArn",
            value=quota_caller_role.role_arn,
            description="Register this role with Prospectus as the quota caller.",
        )
        CfnOutput(self, "ClaimTimeoutSeconds", value=str(claim_timeout_seconds))
        CfnOutput(self, "WorkerEcrRepositoryUri", value=worker_repo.repository_uri)
        CfnOutput(self, "GoogleOAuthSecretArn", value=google_secret.secret_arn)

    def _batch_instance_profile(self) -> iam.CfnInstanceProfile:
        """Create an EC2 instance profile for AWS Batch GPU workers.

        :returns: Instance profile for the Batch compute environment.
        """
        role = iam.Role(
            self,
            "BatchInstanceRole",
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AmazonEC2ContainerServiceforEC2Role"
                )
            ],
        )
        return iam.CfnInstanceProfile(
            self,
            "BatchInstanceProfile",
            roles=[role.role_name],
        )
