"""One CDK stack for the hackathon: fc-<env> (default fc-dev).

Account: CDK_DEFAULT_ACCOUNT (set by the CDK CLI from your credentials).
Region: `-c region=...`, else config/models.json "region" (us-east-1). CDK_DEFAULT_REGION is
NOT used: the CLI fills it from the profile default (e.g. ap-south-1), which would silently
deploy to the wrong region.
Run from infra/ with the repo venv activated (cdk.json runs `python app.py`).

Build the Lambda package first: `python infra/build_lambda.py`.
Then from infra/: `npx aws-cdk@2 deploy --require-approval never`, then `python infra/deploy_web.py`.
"""

import json
import os
import sys
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_amplify as amplify
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_s3 as s3
from constructs import Construct

ROOT = Path(__file__).resolve().parents[1]
LAMBDA_DIR = ROOT / "infra" / "build" / "lambda"
DEFAULT_REGION = json.loads((ROOT / "config" / "models.json").read_text())["region"]


class FactStack(cdk.Stack):
    def __init__(self, scope: Construct, cid: str, env_name: str, **kw) -> None:
        super().__init__(scope, cid, **kw)
        prefix = f"fc-{env_name}"
        fn_name = f"{prefix}-api"

        bucket = s3.Bucket(
            self, "Data",
            bucket_name=f"{prefix}-data-{self.account}",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            cors=[s3.CorsRule(allowed_methods=[s3.HttpMethods.POST], allowed_origins=["*"],
                              allowed_headers=["*"], max_age=3000)],
            lifecycle_rules=[
                s3.LifecycleRule(id="uploads-7d", prefix="uploads/",
                                 expiration=cdk.Duration.days(7)),
                s3.LifecycleRule(id="abort-mpu-1d",
                                 abort_incomplete_multipart_upload_after=cdk.Duration.days(1)),
            ],
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        table = ddb.Table(
            self, "Jobs",
            table_name=f"{prefix}-Jobs",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )

        web = amplify.CfnApp(
            self, "Web",
            name=f"{prefix}-web",
            platform="WEB",
            # SPA: every extension-less path (e.g. /s/:token) serves index.html. The
            # documented regex rule is needed; "/<*>" 404-200 alone answered /s/x with 301 -> 404.
            custom_rules=[
                amplify.CfnApp.CustomRuleProperty(
                    source="</^[^.]+$|\\.(?!(css|gif|ico|jpg|jpeg|js|png|txt|svg|woff|woff2|ttf"
                           "|map|json|webmanifest|webp|pdf)$)([^.]+$)/>",
                    target="/index.html", status="200"),
                amplify.CfnApp.CustomRuleProperty(
                    source="/<*>", target="/index.html", status="404-200"),
            ],
        )
        branch = amplify.CfnBranch(self, "Main", app_id=web.attr_app_id, branch_name="main",
                                   stage="PRODUCTION", enable_auto_build=False)
        app_url = cdk.Fn.join("", ["https://main.", web.attr_default_domain])

        fn = lambda_.Function(
            self, "Api",
            function_name=fn_name,
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.ARM_64,
            handler="backend.api.handler.handler",
            code=lambda_.Code.from_asset(str(LAMBDA_DIR)),
            memory_size=1024,
            timeout=cdk.Duration.minutes(5),
            retry_attempts=0,  # async self-invoke: a job must never run twice
            environment={
                "STORE": "dynamo",
                "JOBS_TABLE": table.table_name,
                "BUCKET": bucket.bucket_name,
                "UPLOAD_BUCKET": bucket.bucket_name,  # B's load_upload reads this name
                "USE_STUBS": "false",  # C's real engine (docs/tasks/C.md)
                "PUBLIC_APP_URL": app_url,
            },
        )
        table.grant_read_write_data(fn)
        bucket.grant_read_write(fn)
        fn_arn = f"arn:aws:lambda:{self.region}:{self.account}:function:{fn_name}"  # fixed name: no cycle
        fn.add_to_role_policy(iam.PolicyStatement(actions=["lambda:InvokeFunction"],
                                                  resources=[fn_arn]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream",
                     "bedrock:Converse"],
            resources=["arn:aws:bedrock:*::foundation-model/*",
                       f"arn:aws:bedrock:*:{self.account}:inference-profile/*"]))
        fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:Rerank"], resources=["*"]))
        # C calls Claude through the Anthropic SDK's Bedrock Mantle endpoint, signed as service
        # "bedrock-mantle". Exact action names unverified while Bedrock is locked: narrow later.
        fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock-mantle:*"], resources=["*"]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["textract:AnalyzeExpense", "textract:DetectDocumentText"], resources=["*"]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["secretsmanager:GetSecretValue"],
            resources=[f"arn:aws:secretsmanager:{self.region}:{self.account}:secret:fc/{env_name}/*"]))

        # No Function URL CORS config: FastAPI's CORSMiddleware (allow *, no credentials)
        # already answers preflights and sets the headers. Configuring both was tested and
        # sent `access-control-allow-origin` twice, which browsers reject.
        url = fn.add_function_url(auth_type=lambda_.FunctionUrlAuthType.NONE)

        cdk.CfnOutput(self, "FunctionUrl", value=url.url)
        cdk.CfnOutput(self, "AmplifyAppId", value=web.attr_app_id)
        cdk.CfnOutput(self, "AmplifyBranch", value=branch.branch_name)
        cdk.CfnOutput(self, "AppUrl", value=app_url)
        cdk.CfnOutput(self, "BucketName", value=bucket.bucket_name)
        cdk.CfnOutput(self, "JobsTable", value=table.table_name)


app = cdk.App()
env_name = app.node.try_get_context("env") or "dev"
account = os.environ.get("CDK_DEFAULT_ACCOUNT") or sys.exit(
    "CDK_DEFAULT_ACCOUNT is not set: run via the CDK CLI with valid AWS credentials.")
region = app.node.try_get_context("region") or DEFAULT_REGION
FactStack(app, f"fc-{env_name}", env_name=env_name,
          env=cdk.Environment(account=account, region=region))
app.synth()
