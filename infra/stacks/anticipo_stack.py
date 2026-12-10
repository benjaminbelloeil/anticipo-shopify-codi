from pathlib import Path

from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigateway as apigw
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_lambda as _lambda
from constructs import Construct

BACKEND = Path(__file__).resolve().parents[2] / "backend"


class AnticipoStack(Stack):
    """Toda la infraestructura: API Gateway, Lambdas en Python y DynamoDB."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        table = ddb.Table(
            self,
            "Charges",
            partition_key=ddb.Attribute(name="pk", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="sk", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            removal_policy=RemovalPolicy.DESTROY,
        )

        def fn(name: str) -> _lambda.Function:
            f = _lambda.Function(
                self,
                name.title().replace("_", ""),
                runtime=_lambda.Runtime.PYTHON_3_12,
                handler=f"lambdas.{name}.handler.handler",
                code=_lambda.Code.from_asset(str(BACKEND), exclude=["tests", "**/__pycache__"]),
                timeout=Duration.seconds(15),
                environment={"TABLE_NAME": table.table_name},
            )
            table.grant_read_write_data(f)
            return f

        create_charge = fn("create_charge")
        pey_webhook = fn("pey_webhook")
        sweeper = fn("sweeper")
        admin = fn("admin")

        api = apigw.RestApi(self, "Api", rest_api_name="anticipo-api")
        api.root.add_resource("shopify").add_resource("orders-create").add_method(
            "POST", apigw.LambdaIntegration(create_charge)
        )
        api.root.add_resource("pey").add_resource("webhook").add_method(
            "POST", apigw.LambdaIntegration(pey_webhook)
        )
        api.root.add_resource("admin").add_proxy(
            default_integration=apigw.LambdaIntegration(admin)
        )

        events.Rule(
            self,
            "SweeperSchedule",
            schedule=events.Schedule.rate(Duration.minutes(1)),
            targets=[targets.LambdaFunction(sweeper)],
        )
