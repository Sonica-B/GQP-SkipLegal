import aws_cdk as cdk
import os
from aws_cdk import (
    Stack,
    aws_s3 as s3,
    aws_iam as iam,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as tasks,  # ✓ ADD THIS
    aws_events as events,
    aws_events_targets as targets,
    aws_lambda as _lambda,
)
from aws_cdk.aws_lambda_python_alpha import PythonFunction
from aws_cdk.aws_s3_notifications import LambdaDestination
from aws_cdk import aws_logs as logs
from constructs import Construct
from pathlib import Path

class Agent1InfraStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # S3 BUCKETS - Create or import based on environment variable
        create_buckets = os.environ.get("CREATE_BUCKETS", "false").lower() == "true"
        
        if create_buckets:
            # Create new buckets
            incoming = s3.Bucket(self, "IncomingBucket",
                bucket_name="agent1-incoming",
                versioned=True,
                encryption=s3.BucketEncryption.S3_MANAGED,
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                event_bridge_enabled=True,
                removal_policy=cdk.RemovalPolicy.RETAIN
            )
            staging = s3.Bucket(self, "StagingBucket",
                bucket_name="agent1-staging",
                versioned=True,
                encryption=s3.BucketEncryption.S3_MANAGED,
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                removal_policy=cdk.RemovalPolicy.RETAIN
            )
            output = s3.Bucket(self, "OutputBucket",
                bucket_name="agent1-output",
                versioned=True,
                encryption=s3.BucketEncryption.S3_MANAGED,
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                event_bridge_enabled=True,
                removal_policy=cdk.RemovalPolicy.RETAIN
            )
            quarantine = s3.Bucket(self, "QuarantineBucket",
                bucket_name="agent1-quarantine",
                versioned=True,
                encryption=s3.BucketEncryption.S3_MANAGED,
                lifecycle_rules=[s3.LifecycleRule(expiration=cdk.Duration.days(30))],
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                removal_policy=cdk.RemovalPolicy.RETAIN
            )
        else:
            # Import existing buckets
            incoming = s3.Bucket.from_bucket_name(self, "IncomingBucket", "agent1-incoming")
            staging = s3.Bucket.from_bucket_name(self, "StagingBucket", "agent1-staging")
            output = s3.Bucket.from_bucket_name(self, "OutputBucket", "agent1-output")
            quarantine = s3.Bucket.from_bucket_name(self, "QuarantineBucket", "agent1-quarantine")

        # Export buckets for other stacks
        self.incoming = incoming
        self.staging = staging
        self.output = output
        self.quarantine = quarantine

        # IAM ROLE FOR LAMBDA
        lambda_role = iam.Role(
            self, "Agent1LambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole")
            ],
            description="Lambda execution role for Agent1 pipeline"
        )

        # Grant permissions
        incoming.grant_read(lambda_role)
        staging.grant_read_write(lambda_role)
        output.grant_read_write(lambda_role)

        # Additional permissions for Textract and Bedrock used by Agent3 RAG
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["textract:DetectDocumentText"],
                resources=["*"]
            )
        )
        lambda_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream"
                ],
                resources=["*"]
            )
        )

        # LAMBDAS
        
        # ListFiles Lambda
        list_files_lambda = PythonFunction(
            self, "ListFilesLambda",
            entry="../agents/agent1/lambdas/list_files_handler",  # ✓ FIXED PATH
            runtime=_lambda.Runtime.PYTHON_3_11,
            index="lambda_function.py",
            handler="lambda_handler",
            role=lambda_role,
            timeout=cdk.Duration.minutes(2),
            memory_size=256,
            environment={
                "INCOMING_BUCKET": incoming.bucket_name
            }
        )

        # Vision Lambda (processes single PDF)
        vision_lambda = PythonFunction(
            self,
            "Agent1VisionLambda",
            entry="../agents/agent1/lambdas/vision_handler",
            runtime=_lambda.Runtime.PYTHON_3_11,
            index="lambda_function.py",
            handler="lambda_handler",
            role=lambda_role,
            timeout=cdk.Duration.minutes(15),
            memory_size=1024,
            environment={
                "STAGING_BUCKET": staging.bucket_name,
                "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", "")
            }
        )

        # Aggregate Lambda
        aggregate_lambda = PythonFunction(
            self, "AggregateLambda",
            entry="../agents/agent1/lambdas/aggregate_handler",  # ✓ FIXED PATH
            runtime=_lambda.Runtime.PYTHON_3_11,
            index="lambda_function.py",
            handler="lambda_handler",
            role=lambda_role,
            timeout=cdk.Duration.minutes(2),
            memory_size=512,
            environment={
                "STAGING_BUCKET": staging.bucket_name,
                "OUTPUT_BUCKET": output.bucket_name
            }
        )

        # Agent2B Lambda
        agent2b_lambda = PythonFunction(
            self, "Agent2BLambda",
            entry="../agents/agent2/agent2b",
            runtime=_lambda.Runtime.PYTHON_3_11,
            index="lambda_function.py",
            handler="lambda_handler",
            role=lambda_role,
            timeout=cdk.Duration.minutes(10),
            memory_size=1024,
            environment={
                "STAGING_BUCKET": staging.bucket_name,
                "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", "")
            }
        )

        # Agent2A Lambda - Reference existing Lambda from Agent2AStack
        agent2a_lambda = _lambda.Function.from_function_name(
            self,
            "Agent2AValidatorLambda",
            function_name="skiplegal-agent2a-validator"
        )
    
        # Agent2C Lambda (Agent3 - Deterministic Field Comparison)
        agent2c_lambda = _lambda.Function(
            self, "Agent2CLambda",
            runtime=_lambda.Runtime.PYTHON_3_11,
            handler="lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("../agents/agent3"),
            role=lambda_role,
            timeout=cdk.Duration.minutes(10),
            memory_size=1024,
            environment={
                "STAGING_BUCKET": staging.bucket_name
            }
        )

        # Agent3 RAG Lambda (runs after Agent2C)
        agent3_rag_lambda = _lambda.Function(
            self, "Agent3RagLambda",
            runtime=_lambda.Runtime.PYTHON_3_11,
            handler="rag_lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("../agents/agent3"),
            role=lambda_role,
            timeout=cdk.Duration.minutes(15),
            memory_size=1024,
            environment={
                "STAGING_BUCKET": staging.bucket_name,
                "INCOMING_BUCKET": incoming.bucket_name,
                "BEDROCK_REGION": os.environ.get("BEDROCK_REGION", "us-east-1"),
                "BEDROCK_EMBED_MODEL_ID": os.environ.get("BEDROCK_EMBED_MODEL_ID", ""),
                "BEDROCK_QA_MODEL_ID": os.environ.get("BEDROCK_QA_MODEL_ID", ""),
                "LOG_LEVEL": "INFO"
            }
        )

        # Final Aggregator Lambda with bundling for reportlab
        final_aggregator_lambda = _lambda.Function(
            self, "FinalAggregatorLambda",
            runtime=_lambda.Runtime.PYTHON_3_11,
            handler="lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("../agents/final_aggregator",
                bundling=cdk.BundlingOptions(
                    image=_lambda.Runtime.PYTHON_3_11.bundling_image,
                    command=[
                        "bash", "-c",
                        "pip install -r requirements.txt -t /asset-output && cp -au . /asset-output"
                    ]
                )
            ),
            role=lambda_role,
            timeout=cdk.Duration.minutes(5),
            memory_size=512,
            environment={
                "STAGING_BUCKET": staging.bucket_name,
                "OUTPUT_BUCKET": output.bucket_name
            }
        )

        # # AGENT 2A: Reference the deployed Lambda
        # agent2a_lambda = _lambda.Function.from_function_name(
        #     self, "Agent2ALambdaRef",
        #     function_name="skiplegal-agent2a-validator"
        # )

        # # # Automatically trigger Agent2A when Agent1 drops a manifest in staging
        # # staging.add_event_notification(
        # #     s3.EventType.OBJECT_CREATED,
        # #     LambdaDestination(agent2a_lambda),
        # #     s3.NotificationKeyFilter(suffix="i129.pdf.json")  # product_<id>/manifest.json
        # # )

                # Fallback states for when agents fail
        agent2a_failed = sfn.Pass(
            self, "Agent2AFailed",
            result=sfn.Result.from_object({
                "status": "failed",
                "agent": "agent2a",
                "message": "Agent2A validation failed"
            }),
            result_path="$.agent2a_result"
        )

        agent2b_failed = sfn.Pass(
            self, "Agent2BFailed",
            result=sfn.Result.from_object({
                "status": "failed",
                "agent": "agent2b",
                "message": "Agent2B validation failed"
            }),
            result_path="$.agent2b_result"
        )

        agent2c_failed = sfn.Pass(
            self, "Agent2CFailed",
            result=sfn.Result.from_object({
                "status": "failed",
                "agent": "agent2c",
                "message": "Agent2C field comparison failed"
            }),
            result_path="$.agent2c_result"
        )

        # Fallback state for Agent3 RAG
        agent3_rag_failed = sfn.Pass(
            self, "Agent3RagFailed",
            result=sfn.Result.from_object({
                "status": "failed",
                "agent": "agent3_rag",
                "message": "Agent3 RAG validation failed"
            }),
            result_path="$.agent3_rag_result"
        )

        # Fallback state for Final Aggregator
        final_aggregator_failed = sfn.Pass(
            self, "FinalAggregatorFailed",
            result=sfn.Result.from_object({
                "status": "failed",
                "agent": "final_aggregator",
                "message": "Final aggregation failed"
            }),
            result_path="$.final_aggregator_result"
        )

        # Task 4a: Agent2A processing (deterministic validation)
        agent2a_task = tasks.LambdaInvoke(
            self, "Agent2ATask",
            lambda_function=agent2a_lambda,
            payload=sfn.TaskInput.from_object({
                "bucket": staging.bucket_name,
                "key": sfn.JsonPath.format("{}/i129.pdf.json", sfn.JsonPath.string_at("$.product_id")),  # FIXED: i129.pdf.json
                "product_id": sfn.JsonPath.string_at("$.product_id")
            }),
            result_path="$.agent2a_result"
        )
        # Catch all errors from Agent2A and continue
        agent2a_task.add_catch(
            agent2a_failed,
            errors=["States.ALL"],
            result_path="$.agent2a_error"
        )

        # Task 4b: Agent2B processing (LLM validation)
        agent2b_task = tasks.LambdaInvoke(
            self, "Agent2BTask",
            lambda_function=agent2b_lambda,
            result_path="$.agent2b_result"
        )
        # Catch all errors from Agent2B and continue
        agent2b_task.add_catch(
            agent2b_failed,
            errors=["States.ALL"],
            result_path="$.agent2b_error"
        )

        # Task 4c: Agent2C processing (deterministic field comparison)
        agent2c_task = tasks.LambdaInvoke(
            self, "Agent2CTask",
            lambda_function=agent2c_lambda,
            result_path="$.agent2c_result"
        )
        # Catch all errors from Agent2C and continue
        agent2c_task.add_catch(
            agent2c_failed,
            errors=["States.ALL"],
            result_path="$.agent2c_error"
        )

        # Task 4d: Agent3 RAG processing (RAG validation over PDFs)
        agent3_rag_task = tasks.LambdaInvoke(
            self, "Agent3RagTask",
            lambda_function=agent3_rag_lambda,
            payload=sfn.TaskInput.from_object({
                "product_id": sfn.JsonPath.string_at("$.product_id")
            }),
            result_path="$.agent3_rag_result"
        )
        agent3_rag_task.add_catch(
            agent3_rag_failed,
            errors=["States.ALL"],
            result_path="$.agent3_rag_error"
        )

        # Task 5: Final Aggregator (combines all agent outputs)
        final_aggregator_task = tasks.LambdaInvoke(
            self, "FinalAggregatorTask",
            lambda_function=final_aggregator_lambda,
            payload=sfn.TaskInput.from_object({
                "product_id": sfn.JsonPath.string_at("$.product_id")
            }),
            result_path="$.final_output"
        )
        final_aggregator_task.add_catch(
            final_aggregator_failed,
            errors=["States.ALL"],
            result_path="$.final_aggregator_error"
        )

        # Parallel state to run Agent2A, Agent2B, and Agent2C concurrently
        # All branches will complete even if one fails due to error handling above
        parallel_validation = sfn.Parallel(
            self, "ParallelValidation",
            result_path="$.validation_results"
        )
        parallel_validation.branch(agent2a_task)
        parallel_validation.branch(agent2b_task)
        parallel_validation.branch(agent2c_task)

        # STEP FUNCTION DEFINITION

        # Task 1: List all PDFs
        list_files_task = tasks.LambdaInvoke(
            self, "ListFilesTask",
            lambda_function=list_files_lambda,
            output_path="$.Payload"
        )

        # Task 2: Process each PDF (Map state for parallel processing)
        process_pdf_task = tasks.LambdaInvoke(
            self, "ProcessPDFTask",
            lambda_function=vision_lambda,
            payload=sfn.TaskInput.from_object({
                "bucket": sfn.JsonPath.string_at("$.bucket"),
                "key": sfn.JsonPath.string_at("$.key"),
                "product_id": sfn.JsonPath.string_at("$.product_id")
            })
        )

        map_state = sfn.Map(
            self, "ProcessAllPDFs",
            items_path="$.files",
            max_concurrency=5,
            result_path="$.results"
        )
        map_state.iterator(process_pdf_task)

        # Task 3: Aggregate results
        aggregate_task = tasks.LambdaInvoke(
            self, "AggregateTask",
            lambda_function=aggregate_lambda,
            output_path="$.Payload"
        )

        # Chain: List → Map → Aggregate → Parallel(Agent2A + Agent2B + Agent2C) → Agent3 RAG → Final Aggregator → Success
        definition = list_files_task \
            .next(map_state) \
            .next(aggregate_task) \
            .next(parallel_validation) \
            .next(agent3_rag_task) \
            .next(final_aggregator_task) \
            .next(sfn.Succeed(self, "Done"))

        # # Task 4: Agent2A Validation - processes i129.pdf.json
        # agent2a_task = tasks.LambdaInvoke(
        #     self, "Agent2AValidationTask",
        #     lambda_function=agent2a_lambda,
        #     payload=sfn.TaskInput.from_object({
        #         "bucket": staging.bucket_name,
        #         "key": sfn.JsonPath.format("{}/i129.pdf.json", sfn.JsonPath.string_at("$.product_id")),
        #         "product_id": sfn.JsonPath.string_at("$.product_id")
        #     }),
        #     output_path="$.Payload"
        # )

        # # Fallback states for when agents fail
        # agent2a_failed = sfn.Pass(
        #     self, "Agent2AFailed",
        #     result=sfn.Result.from_object({
        #         "status": "failed",
        #         "agent": "agent2a",
        #         "message": "Agent2A validation failed"
        #     }),
        #     result_path="$.agent2a_result"
        # )

        # agent2b_failed = sfn.Pass(
        #     self, "Agent2BFailed",
        #     result=sfn.Result.from_object({
        #         "status": "failed",
        #         "agent": "agent2b",
        #         "message": "Agent2B validation failed"
        #     }),
        #     result_path="$.agent2b_result"
        # )

        # # Task 4a: Agent2A processing (deterministic validation)
        # agent2a_task = tasks.LambdaInvoke(
        #     self, "Agent2ATask",
        #     lambda_function=agent2a_lambda,
        #     payload=sfn.TaskInput.from_object({
        #         "bucket": staging.bucket_name,
        #         "key": sfn.JsonPath.format("{}/manifest.json", sfn.JsonPath.string_at("$.product_id")),
        #         "product_id": sfn.JsonPath.string_at("$.product_id")
        #     }),
        #     result_path="$.agent2a_result"
        # )
        # # Catch all errors from Agent2A and continue
        # agent2a_task.add_catch(
        #     agent2a_failed,
        #     errors=["States.ALL"],
        #     result_path="$.agent2a_error"
        # )

        # # Task 4b: Agent2B processing (LLM validation)
        # agent2b_task = tasks.LambdaInvoke(
        #     self, "Agent2BTask",
        #     lambda_function=agent2b_lambda,
        #     result_path="$.agent2b_result"
        # )
        # # Catch all errors from Agent2B and continue
        # agent2b_task.add_catch(
        #     agent2b_failed,
        #     errors=["States.ALL"],
        #     result_path="$.agent2b_error"
        # )

        # # Parallel state to run Agent2A and Agent2B concurrently
        # # Both branches will complete even if one fails due to error handling above
        # parallel_validation = sfn.Parallel(
        #     self, "ParallelValidation",
        #     result_path="$.validation_results"
        # )
        # parallel_validation.branch(agent2a_task)
        # parallel_validation.branch(agent2b_task)

        # # Chain: List → Map → Aggregate → Parallel(Agent2A + Agent2B) → Success
        # definition = list_files_task \
        #     .next(map_state) \
        #     .next(aggregate_task) \
        #     .next(sfn.Succeed(self, "Done"))

        # Step Function IAM Role
        step_role = iam.Role(
            self, "Agent1PipelineRole",
            assumed_by=iam.ServicePrincipal("states.amazonaws.com"),
            description="Step Function execution role for Agent1 pipeline"
        )

        # Grant Step Function permission to invoke Lambdas
        list_files_lambda.grant_invoke(step_role)
        vision_lambda.grant_invoke(step_role)
        aggregate_lambda.grant_invoke(step_role)
        agent2a_lambda.grant_invoke(step_role)
        agent2b_lambda.grant_invoke(step_role)
        agent2c_lambda.grant_invoke(step_role)
        agent3_rag_lambda.grant_invoke(step_role)
        final_aggregator_lambda.grant_invoke(step_role)

        # Create State Machine
        state_machine = sfn.StateMachine(
            self, "Agent1Pipeline",
            definition=definition,
            role=step_role,
            timeout=cdk.Duration.minutes(30)
        )

        # EventBridge Rule - Trigger Step Function on .complete file
        events.Rule(
            self, "TriggerBatchPipeline",
            event_pattern=events.EventPattern(
                source=["aws.s3"],
                detail_type=["Object Created"],
                detail={
                    "bucket": {"name": [incoming.bucket_name]},
                    "object": {"key": [{"suffix": ".complete"}]}
                }
            ),
            targets=[targets.SfnStateMachine(state_machine)]
        )
# import aws_cdk as cdk
# import os
# from aws_cdk import (
#     Stack,
#     aws_s3 as s3,
#     aws_iam as iam,
#     aws_stepfunctions as sfn,
#     aws_events as events,
#     aws_events_targets as targets,
#     aws_lambda as _lambda,
#     aws_lambda_event_sources as _lambda_event_sources
# )
# from aws_cdk.aws_lambda_python_alpha import PythonFunction
# from constructs import Construct

# class Agent1InfraStack(Stack):

#     def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
#         super().__init__(scope, construct_id, **kwargs)

       
#         # S3 BUCKETS
      
#         incoming = s3.Bucket(self, "IncomingBucket",
#             bucket_name="agent1-incoming",
#             versioned=True,
#             encryption=s3.BucketEncryption.S3_MANAGED,
#             block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
#             event_bridge_enabled=True
#         )

#         staging = s3.Bucket(self, "StagingBucket",
#             bucket_name="agent1-staging",
#             versioned=True,
#             encryption=s3.BucketEncryption.S3_MANAGED,
#             block_public_access=s3.BlockPublicAccess.BLOCK_ALL
#         )

#         output = s3.Bucket(self, "OutputBucket",
#             bucket_name="agent1-output",
#             versioned=True,
#             encryption=s3.BucketEncryption.S3_MANAGED,
#             block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
#             event_bridge_enabled=True
#         )

#         quarantine = s3.Bucket(self, "QuarantineBucket",
#             bucket_name="agent1-quarantine",
#             versioned=True,
#             encryption=s3.BucketEncryption.S3_MANAGED,
#             lifecycle_rules=[s3.LifecycleRule(expiration=cdk.Duration.days(30))],
#             block_public_access=s3.BlockPublicAccess.BLOCK_ALL
#         )

#         # Export bucket names if needed
#         self.incoming = incoming
#         self.staging = staging
#         self.output = output
#         self.quarantine = quarantine

       
#         # IAM ROLE FOR LAMBDA
       
#         lambda_role = iam.Role(
#             self, "Agent1LambdaRole",
#             assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
#             managed_policies=[
#                 iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole")
#             ]
#         )

#         # Allow Lambda to read incoming + write staging/output
#         incoming.grant_read(lambda_role)
#         staging.grant_read_write(lambda_role)
#         output.grant_read_write(lambda_role)

        
#         # LAYERS
    
#         # image_ops_layer = _lambda.LayerVersion(
#         #     self, "ImageOpsLayer",
#         #     code=_lambda.Code.from_asset("../agents/agent1/lambdas/layers/image_ops"),
#         #     compatible_runtimes=[_lambda.Runtime.PYTHON_3_11]
#         # )

#         # pdf_render_layer = _lambda.LayerVersion(
#         #     self, "PdfRenderLayer",
#         #     code=_lambda.Code.from_asset("../agents/agent1/lambdas/layers/pdf_render"),
#         #     compatible_runtimes=[_lambda.Runtime.PYTHON_3_11]
#         # )

#         # phash_layer = _lambda.LayerVersion(
#         #     self, "PerceptualHashLayer",
#         #     code=_lambda.Code.from_asset("../agents/agent1/lambdas/layers/perceptual_hash"),
#         #     compatible_runtimes=[_lambda.Runtime.PYTHON_3_11]
#         # )

#         # shared_utils_layer = _lambda.LayerVersion(
#         #     self, "SharedUtilsLayer",
#         #     code=_lambda.Code.from_asset("../agents/agent1/lambdas/layers/shared_utils"),
#         #     compatible_runtimes=[_lambda.Runtime.PYTHON_3_11]
#         # )

        
#         # VISION API LAMBDA (MAIN)
      
#          # ListFiles Lambda
#         list_files_lambda = _lambda.Function(
#             self, "ListFilesLambda",
#             runtime=_lambda.Runtime.PYTHON_3_11,
#             handler="list_files_lambda.lambda_handler",
#             code=_lambda.Code.from_asset("../agents/agent1/lambdas"),
#             timeout=cdk.Duration.minutes(5),
#             memory_size=256,
#         )

#         # ProcessBatch Lambda
#         process_batch_lambda = _lambda.Function(
#             self, "ProcessBatchLambda",
#             runtime=_lambda.Runtime.PYTHON_3_11,
#             handler="process_batch_lambda.lambda_handler",
#             code=_lambda.Code.from_asset("../agents/agent1/lambdas"),
#             timeout=cdk.Duration.minutes(15),
#             memory_size=1024,
#         )

#         # Step Function Tasks
#         list_files_task = tasks.LambdaInvoke(
#             self, "ListFilesTask",
#             lambda_function=list_files_lambda,
#             output_path="$.Payload"
#         )

#         process_batch_task = tasks.LambdaInvoke(
#             self, "ProcessBatchTask",
#             lambda_function=process_batch_lambda,
#             input_path="$.files",
#             output_path="$.Payload"
#         )

#         # State Machine Definition
#         definition = list_files_task.next(process_batch_task)

#         state_machine = sfn.StateMachine(
#             self, "BatchProcessingStateMachine",
#             definition=definition,
#             timeout=cdk.Duration.minutes(30),
#         )

#         from aws_cdk.aws_lambda_python_alpha import PythonFunction

#                 # Add layer before vision_lambda
#         vision_lambda = PythonFunction(
#             self,
#             "Agent1VisionLambda",
#             entry="../agents/agent1/lambdas/vision_handler",
#             runtime=_lambda.Runtime.PYTHON_3_11,
#             index="lambda_function.py",
#             handler="lambda_handler",
#             role=lambda_role,
#             timeout=cdk.Duration.minutes(15),
#             memory_size=1024,
#             environment={
#                 "STAGING_BUCKET": staging.bucket_name,
#                 "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY", "")
#             }
#         )




#         from aws_cdk.aws_s3_notifications import LambdaDestination

#         incoming.add_event_notification(
#             s3.EventType.OBJECT_CREATED,
#             LambdaDestination(vision_lambda),
#             s3.NotificationKeyFilter(suffix="pdf")
#         )

#         # # S3 trigger for Vision Lambda
#         # vision_lambda.add_event_source(
#         #     _lambda_event_sources.S3EventSource(
#         #         incoming,
#         #         events=[s3.EventType.OBJECT_CREATED],
#         #         filters=[s3.NotificationKeyFilter(prefix="", suffix="")]
#         #     )
#         # )

#         # -------------------------------
#         # STEP FUNCTION PIPELINE
#         # -------------------------------
#         # definition = sfn.Pass(self, "ReceiveUpload")
#         # last_state = definition
#         # for state_name in [
#         #     "VirusScan", "PDFSanity", "PageRender", "QualityScore",
#         #     "BlankDupDetect", "PageClassify", "GroupDocs",
#         #     "CompletenessCheck", "WriteManifest"
#         # ]:
#         #     new_state = sfn.Pass(self, state_name)
#         #     last_state.next(new_state)
#         #     last_state = new_state

#         # final_state = sfn.Succeed(self, "Done")
#         # last_state.next(final_state)

#         # step_role = iam.Role(
#         #     self, "Agent1PipelineRole",
#         #     assumed_by=iam.ServicePrincipal("states.amazonaws.com")
#         # )

#         # sm = sfn.StateMachine(
#         #     self, "Agent1Pipeline",
#         #     state_machine_name="Agent1Pipeline",
#         #     definition=definition,
#         #     role=step_role
#         # )

#         # EventBridge rule → triggers Step Function when new file arrives
#         events.Rule(
#             self, "TriggerOnIncoming",
#             event_pattern=events.EventPattern(
#                 source=["aws.s3"],
#                 detail_type=["Object Created"],
#                 detail={"bucket": {"name": [incoming.bucket_name]}}
#             ),
#             targets=[targets.SfnStateMachine(sm)]
#         )
