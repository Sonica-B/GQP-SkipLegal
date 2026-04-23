import os
import sys
import aws_cdk as cdk

# Add agent2a-infra to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "agents", "agent2-infra"))

from agent1_infra.agent1_infra_stack import Agent1InfraStack
from infra.agent2a_stack import Agent2AStack

app = cdk.App()

env = cdk.Environment(
    account=os.getenv('CDK_DEFAULT_ACCOUNT'),
    region=os.getenv('CDK_DEFAULT_REGION', 'us-east-2')
)

# Deploy Agent2A first (creates the Lambda)
agent2a_stack = Agent2AStack(app, "Agent2AStack", env=env)

# Deploy Agent1 (references the Lambda)
agent1_stack = Agent1InfraStack(app, "Agent1InfraStack", env=env)
agent1_stack.add_dependency(agent2a_stack)

app.synth()