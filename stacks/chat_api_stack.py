import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_apigateway as apigw,
    aws_dynamodb as dynamodb,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_secretsmanager as sm,
)
from constructs import Construct


class ChatApiStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # ── DynamoDB: chat session history ──────────────────────────────────
        sessions_table = dynamodb.Table(
            self,
            "ChatSessions",
            table_name="chat-sessions",
            partition_key=dynamodb.Attribute(
                name="sessionId", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
            time_to_live_attribute="ttl",  # sessions expire after N days (set in app)
        )

        # ── Secrets (pre-created; stack just references the ARNs) ───────────
        # Each secret is created empty; values must be populated before first use.
        openai_secret = sm.Secret(
            self, "OpenAISecret",
            secret_name="chat-api/openai",
            description='{"api_key": "<your OpenAI key>"}',
        )
        jira_secret = sm.Secret(
            self, "JiraSecret",
            secret_name="chat-api/jira",
            description='{"base_url":"https://your-org.atlassian.net","email":"x@y.com","api_token":"..."}',
        )
        confluence_secret = sm.Secret(
            self, "ConfluenceSecret",
            secret_name="chat-api/confluence",
            description='{"base_url":"https://your-org.atlassian.net","email":"x@y.com","api_token":"..."}',
        )
        github_secret = sm.Secret(
            self, "GitHubSecret",
            secret_name="chat-api/github",
            description='{"token": "<GitHub PAT with read:repo,read:org>"}',
        )
        api_auth_secret = sm.Secret(
            self, "ApiAuthSecret",
            secret_name="chat-api/api-auth",
            description='{"token": "<Bearer token for all internal API calls>"}',
        )

        # ── Lambda ──────────────────────────────────────────────────────────
        fn = lambda_.Function(
            self,
            "ChatHandler",
            function_name="chat-api-handler",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.lambda_handler",
            code=lambda_.Code.from_asset(
                "lambda",
                bundling=cdk.BundlingOptions(
                    image=lambda_.Runtime.PYTHON_3_12.bundling_image,
                    command=[
                        "bash",
                        "-c",
                        "pip install -r requirements.txt -t /asset-output --quiet "
                        "&& cp -r . /asset-output",
                    ],
                ),
            ),
            timeout=Duration.seconds(60),
            memory_size=512,
            environment={
                "SESSIONS_TABLE": sessions_table.table_name,
                "API_USAGE_TABLE": "api-usage",          # existing table name
                "OPENAI_SECRET_ARN": openai_secret.secret_arn,
                "JIRA_SECRET_ARN": jira_secret.secret_arn,
                "CONFLUENCE_SECRET_ARN": confluence_secret.secret_arn,
                "GITHUB_SECRET_ARN": github_secret.secret_arn,
                "OPENAI_MODEL": "gpt-4o",
                "MOCK_MODE": "true",             # set to "false" when real api-usage table is ready
                "API_AUTH_SECRET_ARN": api_auth_secret.secret_arn,
            },
        )

        # ── IAM: sessions table (read/write) ────────────────────────────────
        sessions_table.grant_read_write_data(fn)

        # ── IAM: existing api-usage table (read-only) ────────────────────────
        fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["dynamodb:GetItem", "dynamodb:Query", "dynamodb:Scan"],
                resources=[
                    f"arn:aws:dynamodb:{self.region}:{self.account}:table/api-usage",
                    f"arn:aws:dynamodb:{self.region}:{self.account}:table/api-usage/index/*",
                ],
            )
        )

        # ── IAM: Secrets (read-only) ────────────────────────────────────────
        for secret in [openai_secret, jira_secret, confluence_secret, github_secret, api_auth_secret]:
            secret.grant_read(fn)

        # ── API Gateway ──────────────────────────────────────────────────────
        log_group = cdk.aws_logs.LogGroup(
            self,
            "ApiAccessLogs",
            log_group_name="/aws/apigateway/chat-api",
            removal_policy=RemovalPolicy.RETAIN,
        )

        api = apigw.RestApi(
            self,
            "ChatApi",
            rest_api_name="chat-api",
            description="GenAI chat endpoint for consumers, product owners, and developers",
            deploy_options=apigw.StageOptions(
                stage_name="v1",
                access_log_destination=apigw.LogGroupLogDestination(log_group),
                access_log_format=apigw.AccessLogFormat.json_with_standard_fields(),
                throttling_rate_limit=100,
                throttling_burst_limit=200,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=["POST", "OPTIONS"],
                allow_headers=["Content-Type", "x-api-key"],
            ),
        )

        chat_resource = api.root.add_resource("chat")
        chat_resource.add_method(
            "POST",
            apigw.LambdaIntegration(fn, timeout=Duration.seconds(55)),
            api_key_required=True,
            method_responses=[
                apigw.MethodResponse(status_code="200"),
                apigw.MethodResponse(status_code="400"),
                apigw.MethodResponse(status_code="500"),
            ],
        )

        # ── API key + usage plan ─────────────────────────────────────────────
        api_key = api.add_api_key("DefaultApiKey", api_key_name="chat-api-default-key")
        plan = api.add_usage_plan(
            "DefaultUsagePlan",
            name="chat-api-default",
            throttle=apigw.ThrottleSettings(rate_limit=100, burst_limit=200),
            quota=apigw.QuotaSettings(limit=10_000, period=apigw.Period.DAY),
        )
        plan.add_api_stage(stage=api.deployment_stage)
        plan.add_api_key(api_key)

        # ── Outputs ──────────────────────────────────────────────────────────
        cdk.CfnOutput(self, "ApiUrl", value=f"{api.url}chat", description="POST /chat endpoint")
        cdk.CfnOutput(self, "ApiKeyId", value=api_key.key_id, description="Retrieve value via AWS console or CLI")
        cdk.CfnOutput(self, "SessionsTable", value=sessions_table.table_name)
