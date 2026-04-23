"""
Agent2A CDK Stack - Validation and Normalization Infrastructure

This stack deploys the Agent2A validator Lambda function and configures
S3 event notifications to trigger validation when Agent1 produces manifests.
"""

from aws_cdk import (
    Stack,
    Duration,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_s3_notifications as s3n,
    aws_iam as iam,
    aws_events as events,
    aws_events_targets as targets,
    aws_logs as logs,
    BundlingOptions,
)
from constructs import Construct
from pathlib import Path


class Agent2AStack(Stack):
    """
    CDK Stack for Agent2A validation infrastructure.

    Deploys:
    - Lambda function for deterministic validation
    - S3 event notification triggers
    - EventBridge rules for pipeline orchestration
    - IAM roles and permissions
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        bucket: s3.Bucket = None,
        output_bucket: s3.Bucket = None,
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Resolve bucket references
        staging_bucket = bucket if bucket else None

        # Get the agent2a directory path
        # Stack is at agents/agent2/infra/, but code is at agents/agent2a/
        agent2a_root = Path(__file__).resolve().parent.parent.parent / "agent2a"

        # Create Lambda function for Agent2A validation
        # Using custom bundling to install only necessary dependencies
        validator_lambda = _lambda.Function(
            self,
            "Agent2AValidatorLambda",
            function_name="skiplegal-agent2a-validator",
            runtime=_lambda.Runtime.PYTHON_3_11,
            handler="handler_vision_only.handler",
            code=_lambda.Code.from_asset(
                str(agent2a_root),
                bundling=BundlingOptions(
                    image=_lambda.Runtime.PYTHON_3_11.bundling_image,
                    command=[
                        "bash", "-c",
                        " && ".join([
                            "pip install --no-cache-dir -r requirements.txt -t /asset-output",
                            "cp -r . /asset-output",
                            # Remove boto3/botocore since they're provided by Lambda
                            "rm -rf /asset-output/boto3* /asset-output/botocore*",
                            # Remove unnecessary botocore data to reduce size
                            "find /asset-output -type d -name 'tests' -exec rm -rf {} + 2>/dev/null || true",
                            "find /asset-output -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true",
                        ])
                    ],
                )
            ),
            timeout=Duration.minutes(5),
            memory_size=1024,
            environment={
                "LOG_LEVEL": "INFO",
                "AGENT2A_S3_OUTPUT_BUCKET": "agent1-staging",
                "AGENT2A_S3_STAGING_BUCKET": "agent1-staging",
                "AGENT2A_OUTPUT_PREFIX": "agent2a",
                "AGENT2A_SCORE_THRESHOLD_PASS": "80",
                "AGENT2A_SCORE_THRESHOLD_REVIEW": "70",
                "AGENT2A_VALIDATION_STRICTNESS": "STANDARD",
                "AGENT2A_VISION_API_MODE": "true",
                "AGENT2A_DISABLE_CONFIDENCE_FOR_VISION": "true",
                "PYTHONPATH": "/var/task/src"
            },
            log_retention=logs.RetentionDays.ONE_WEEK,
            description="Agent2A deterministic validation and normalization"
        )

        # Grant S3 permissions to read from all agent1 buckets
        validator_lambda.add_to_role_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:ListBucket"
                ],
                resources=[
                    "arn:aws:s3:::agent1-incoming/*",
                    "arn:aws:s3:::agent1-incoming",
                    "arn:aws:s3:::agent1-staging/*",
                    "arn:aws:s3:::agent1-staging",
                    "arn:aws:s3:::agent1-output/*",
                    "arn:aws:s3:::agent1-output",
                    "arn:aws:s3:::agent1-quarantine/*",
                    "arn:aws:s3:::agent1-quarantine"
                ]
            )
        )

        # Grant EventBridge permissions for emitting events
        validator_lambda.add_to_role_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["events:PutEvents"],
                resources=["*"]
            )
        )

        # Note: S3 event notifications will be configured in Agent1InfraStack
        # since that's where the agent1-output bucket is created

        # Create EventBridge rule for Agent2A completion events
        # This allows other agents to subscribe to validation completion
        completion_rule = events.Rule(
            self,
            "Agent2ACompletionRule",
            rule_name="agent2a-validation-completed",
            description="Triggered when Agent2A completes validation",
            event_pattern=events.EventPattern(
                source=["skiplegal.agent2a"],
                detail_type=["validation.completed"]
            ),
            enabled=True
        )

        # Store references for cross-stack access
        self.validator_lambda = validator_lambda
        self.completion_rule = completion_rule


    def add_s3_trigger(self, bucket: s3.Bucket, prefix: str = "", suffix: str = "manifest.json"):
        """
        Add S3 event notification to trigger this Lambda.

        This method should be called from the Agent1InfraStack to set up
        the trigger on the agent1-output bucket.

        Args:
            bucket: S3 bucket to monitor
            prefix: S3 key prefix filter (e.g., "processed/")
            suffix: S3 key suffix filter (e.g., "manifest.json")
        """
        notification = s3n.LambdaDestination(self.validator_lambda)

        bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            notification,
            s3.NotificationKeyFilter(prefix=prefix, suffix=suffix)
        )
