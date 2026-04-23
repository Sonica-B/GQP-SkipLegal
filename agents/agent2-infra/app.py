#!/usr/bin/env python3
"""
CDK App for Agent2A Infrastructure
"""
import aws_cdk as cdk
from infra.agent2a_stack import Agent2AStack

app = cdk.App()

# Deploy Agent2A stack
Agent2AStack(
    app,
    "Agent2AStack",
    description="Agent2A validation and normalization infrastructure"
)

app.synth()
