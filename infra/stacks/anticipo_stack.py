from pathlib import Path

from aws_cdk import CfnOutput, CfnParameter, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_logs as logs
from constructs import Construct

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class AnticipoStack(Stack):
    """Toda la infraestructura: API Gateway, Lambdas en Python y DynamoDB."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Secretos como parámetros NoEcho: nunca en el código.
        def secret(name: str, description: str) -> str:
            return CfnParameter(self, name, type="String", no_echo=True, description=description).value_as_string

        env = {
            "PEY_API_KEY": secret("PeyApiKey", "API key de pey"),
            "PEY_WEBHOOK_SECRET": secret("PeyWebhookSecret", "Secreto del webhook de pey (whsec_...)"),
            "SHOPIFY_API_SECRET": secret("ShopifyApiSecret", "Client secret de la app (Dev Dashboard)"),
            "SHOPIFY_CLIENT_ID": CfnParameter(self, "ShopifyClientId", type="String",
                                              description="Client ID de la app (Dev Dashboard)").value_as_string,
            "SHOPIFY_SHOP": CfnParameter(self, "ShopifyShop", type="String",
                                         description="Dominio de la tienda, p. ej. mi-tienda.myshopify.com").value_as_string,
        }

        table = ddb.Table(
            self,
            "Charges",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True),
            removal_policy=RemovalPolicy.DESTROY,
        )
        table.add_global_secondary_index(
            index_name="pending-index",
            partition_key=ddb.Attribute(name="pending", type=ddb.AttributeType.STRING),
        )
        table.add_global_secondary_index(
            index_name="order-index",
            partition_key=ddb.Attribute(name="order_pk", type=ddb.AttributeType.STRING),
        )

        def fn(name: str) -> _lambda.Function:
            # Log group explícito: evita la Lambda auxiliar (Node) que crea log_retention.
            log_group = logs.LogGroup(self, f"{name}-logs", retention=logs.RetentionDays.ONE_MONTH,
                                      removal_policy=RemovalPolicy.DESTROY)
            f = _lambda.Function(
                self,
                name.title().replace("_", ""),
                runtime=_lambda.Runtime.PYTHON_3_12,
                architecture=_lambda.Architecture.ARM_64,
                handler=f"lambdas.{name}.handler.handler",
                code=_lambda.Code.from_asset(str(BACKEND), exclude=["tests", "**/__pycache__"]),
                timeout=Duration.seconds(20),
                environment={"TABLE_NAME": table.table_name, **env},
                log_group=log_group,
            )
            table.grant_read_write_data(f)
            return f

        create_charge = fn("create_charge")
        pey_webhook = fn("pey_webhook")
        sweeper = fn("sweeper")
        status = fn("status")
        admin = fn("admin")
        pay = fn("pay")
        compliance = fn("compliance")

        api = apigw.RestApi(
            self,
            "Api",
            rest_api_name="anticipo-api",
            deploy_options=apigw.StageOptions(throttling_rate_limit=20, throttling_burst_limit=40),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS, allow_methods=["GET", "POST"],
                allow_headers=["Authorization", "Content-Type"]),
        )
        shopify_res = api.root.add_resource("shopify")
        shopify_res.add_resource("orders-create").add_method("POST", apigw.LambdaIntegration(create_charge))
        # Webhooks obligatorios de privacidad (customers/data_request, customers/redact, shop/redact).
        shopify_res.add_resource("compliance").add_method("POST", apigw.LambdaIntegration(compliance))
        api.root.add_resource("pey").add_resource("webhook").add_method(
            "POST", apigw.LambdaIntegration(pey_webhook))
        api.root.add_resource("status").add_method("GET", apigw.LambdaIntegration(status))
        api.root.add_resource("admin").add_proxy(default_integration=apigw.LambdaIntegration(admin))
        api.root.add_resource("pay").add_resource("{id}").add_method("GET", apigw.LambdaIntegration(pay))

        events.Rule(
            self,
            "SweeperSchedule",
            schedule=events.Schedule.rate(Duration.minutes(1)),
            targets=[targets.LambdaFunction(sweeper)],
        )

        CfnOutput(self, "ApiUrl", value=api.url)
