"""One CDK stack for the hackathon: fc-dev (us-east-1).

Build the Lambda package first: `python infra/build_lambda.py`.
Then from infra/: `npx aws-cdk@2 deploy --require-approval never`, then `python infra/deploy_web.py`.
"""

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_amplify as amplify
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_s3 as s3
from constructs import Construct

ACCOUNT = "391108129013"
REGION = "us-east-1"
LAMBDA_DIR = Path(__file__).resolve().parent / "build" / "lambda"


class FactStack(cdk.Stack):
    def __init__(self, scope: Construct, cid: str, env_name: str, **kw) -> None:
        super().__init__(scope, cid, **kw)
        prefix = f"fc-{env_name}"
        fn_name = f"{prefix}-api"

        bucket = s3.Bucket(
            self, "Data",
            bucket_name=f"{prefix}-data-{ACCOUNT}",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            cors=[s3.CorsRule(allowed_methods=[s3.HttpMethods.POST], allowed_origins=["*"],
                              allowed_headers=["*"], max_age=3000)],
            lifecycle_rules=[s3.LifecycleRule(id="uploads-7d", prefix="uploads/",
                                              expiration=cdk.Duration.days(7))],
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
                "PUBLIC_APP_URL": app_url,
            },
        )
        table.grant_read_write_data(fn)
        bucket.grant_read_write(fn)
        fn_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{fn_name}"  # fixed name: no cycle
        fn.add_to_role_policy(iam.PolicyStatement(actions=["lambda:InvokeFunction"],
                                                  resources=[fn_arn]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream",
                     "bedrock:Converse"],
            resources=["arn:aws:bedrock:*::foundation-model/*",
                       f"arn:aws:bedrock:*:{ACCOUNT}:inference-profile/*"]))
        fn.add_to_role_policy(iam.PolicyStatement(actions=["bedrock:Rerank"], resources=["*"]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["textract:AnalyzeExpense", "textract:DetectDocumentText"], resources=["*"]))
        fn.add_to_role_policy(iam.PolicyStatement(
            actions=["secretsmanager:GetSecretValue"],
            resources=[f"arn:aws:secretsmanager:{REGION}:{ACCOUNT}:secret:fc/{env_name}/*"]))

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
FactStack(app, f"fc-{env_name}", env_name=env_name,
          env=cdk.Environment(account=ACCOUNT, region=REGION))
app.synth()
