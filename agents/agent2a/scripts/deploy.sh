#!/bin/bash

# Deployment script for Agent 2A
# This script packages and deploys Agent 2A to AWS Lambda

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
AGENT_NAME="agent2a"
LAMBDA_FUNCTION_NAME="skiplegal-agent2a-validator"
REGION=${AWS_REGION:-"us-east-2"}
RUNTIME="python3.11"
TIMEOUT=300
MEMORY=1024

# Paths
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"
SRC_DIR="$PROJECT_ROOT/src"
DIST_DIR="$PROJECT_ROOT/dist"
HANDLER_FILE="$PROJECT_ROOT/handler_vision_only.py"
REQUIREMENTS_FILE="$PROJECT_ROOT/requirements.txt"

echo -e "${GREEN}[DEPLOYING] Agent 2A to AWS Lambda${NC}"
echo "=================================="

# Step 1: Clean and prepare distribution directory
echo -e "\n${YELLOW}Step 1: Preparing distribution directory${NC}"
rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR/package"

# Step 2: Copy source code and handler
echo -e "\n${YELLOW}Step 2: Copying source code${NC}"
cp -r "$SRC_DIR" "$DIST_DIR/package/"
cp "$HANDLER_FILE" "$DIST_DIR/package/"

# Step 3: Install dependencies
echo -e "\n${YELLOW}Step 3: Installing dependencies${NC}"
cd "$DIST_DIR/package"
pip install -r "$REQUIREMENTS_FILE" -t . --upgrade

# Step 4: Create deployment package
echo -e "\n${YELLOW}Step 4: Creating deployment package${NC}"
cd "$DIST_DIR/package"
zip -r ../agent2a-lambda.zip . -x "*.pyc" -x "__pycache__/*"

# Step 5: Check if Lambda function exists
echo -e "\n${YELLOW}Step 5: Checking Lambda function${NC}"
if aws lambda get-function --function-name "$LAMBDA_FUNCTION_NAME" --region "$REGION" 2>/dev/null; then
    echo "Lambda function exists, updating code..."

    # Update function code
    aws lambda update-function-code \
        --function-name "$LAMBDA_FUNCTION_NAME" \
        --zip-file "fileb://$DIST_DIR/agent2a-lambda.zip" \
        --region "$REGION"

    # Wait until the code update finishes to avoid ResourceConflictException on the next config call
    aws lambda wait function-updated --function-name "$LAMBDA_FUNCTION_NAME" --region "$REGION"

    echo -e "${GREEN}[OK] Lambda function code updated${NC}"
else
    echo "Lambda function does not exist, creating..."

    # Get default role ARN (you should customize this)
    ROLE_ARN="arn:aws:iam::$(aws sts get-caller-identity --query Account --output text):role/lambda-execution-role"

    # Create new function
    aws lambda create-function \
        --function-name "$LAMBDA_FUNCTION_NAME" \
        --runtime "$RUNTIME" \
        --role "$ROLE_ARN" \
        --handler "handler_vision_only.handler" \
        --zip-file "fileb://$DIST_DIR/agent2a-lambda.zip" \
        --timeout "$TIMEOUT" \
        --memory-size "$MEMORY" \
        --region "$REGION" \
        --environment "Variables={
            AGENT2A_S3_OUTPUT_BUCKET=agent1-output,
            AGENT2A_S3_STAGING_BUCKET=agent1-staging,
            AGENT2A_S3_QUARANTINE_BUCKET=agent1-quarantine,
            AGENT2A_LOG_LEVEL=INFO
        }"

    echo -e "${GREEN}[OK] Lambda function created${NC}"
fi

# Step 6: Update function configuration
echo -e "\n${YELLOW}Step 6: Updating function configuration${NC}"
aws lambda update-function-configuration \
    --function-name "$LAMBDA_FUNCTION_NAME" \
    --handler "handler_vision_only.handler" \
    --timeout "$TIMEOUT" \
    --memory-size "$MEMORY" \
    --region "$REGION"

# Step 7: Add S3 trigger (if not exists)
echo -e "\n${YELLOW}Step 7: Configuring S3 trigger${NC}"
BUCKET_NAME="agent1-output"

# Check if permission exists
if ! aws lambda get-policy --function-name "$LAMBDA_FUNCTION_NAME" --region "$REGION" 2>/dev/null | grep -q "s3.amazonaws.com"; then
    # Add permission for S3 to invoke Lambda
    aws lambda add-permission \
        --function-name "$LAMBDA_FUNCTION_NAME" \
        --statement-id "s3-trigger-permission" \
        --action "lambda:InvokeFunction" \
        --principal "s3.amazonaws.com" \
        --source-arn "arn:aws:s3:::$BUCKET_NAME" \
        --region "$REGION"

    echo -e "${GREEN}[OK] S3 trigger permission added${NC}"
fi

# Step 8: Create EventBridge rule (optional)
echo -e "\n${YELLOW}Step 8: Setting up EventBridge rule${NC}"
RULE_NAME="agent2a-completion-rule"

# Create rule for Agent 2A completion events
aws events put-rule \
    --name "$RULE_NAME" \
    --event-pattern '{
        "source": ["skiplegal.agent2a"],
        "detail-type": ["agent2a.validation.completed"]
    }' \
    --state "ENABLED" \
    --region "$REGION" 2>/dev/null || echo "Rule already exists"

echo -e "${GREEN}[OK] EventBridge rule configured${NC}"

# Step 9: Clean up
echo -e "\n${YELLOW}Step 9: Cleaning up${NC}"
rm -rf "$DIST_DIR"

# Summary
echo -e "\n${GREEN}=====================================${NC}"
echo -e "${GREEN}[SUCCESS] Agent 2A Deployment Complete!${NC}"
echo -e "${GREEN}=====================================${NC}"
echo ""
echo "Lambda Function: $LAMBDA_FUNCTION_NAME"
echo "Region: $REGION"
echo "Runtime: $RUNTIME"
echo "Memory: ${MEMORY}MB"
echo "Timeout: ${TIMEOUT}s"
echo ""
echo -e "${YELLOW}Next Steps:${NC}"
echo "1. Configure S3 bucket notification to trigger Lambda on manifest.json upload"
echo "2. Update IAM role with necessary permissions for S3, EventBridge"
echo "3. Test with: aws lambda invoke --function-name $LAMBDA_FUNCTION_NAME output.json"
echo ""
