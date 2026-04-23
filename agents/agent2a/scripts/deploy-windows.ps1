# Deployment script for Agent 2A on Windows
# This script packages and deploys Agent 2A to AWS Lambda

param(
    [string]$Region = "us-east-2",
    [string]$FunctionName = "skiplegal-agent2a-validator"
)

$ErrorActionPreference = "Stop"

# Colors for output
function Write-Success { Write-Host $args[0] -ForegroundColor Green }
function Write-Info { Write-Host $args[0] -ForegroundColor Yellow }
function Write-Error { Write-Host $args[0] -ForegroundColor Red }

# Configuration
$RUNTIME = "python3.11"
$TIMEOUT = 300
$MEMORY = 1024

# Paths
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$SrcDir = Join-Path $ProjectRoot "src"
$DistDir = Join-Path $ProjectRoot "dist"
$HandlerFile = Join-Path $ProjectRoot "handler_i129.py"
$RequirementsFile = Join-Path $ProjectRoot "requirements.txt"

Write-Success "[DEPLOYING] Agent 2A to AWS Lambda"
Write-Host "=================================="

# Step 1: Clean and prepare distribution directory
Write-Info "`nStep 1: Preparing distribution directory"
if (Test-Path $DistDir) {
    Remove-Item -Path $DistDir -Recurse -Force
}
New-Item -ItemType Directory -Path $DistDir | Out-Null
New-Item -ItemType Directory -Path "$DistDir\package" | Out-Null

# Step 2: Copy source code and handler
Write-Info "`nStep 2: Copying source code"
Copy-Item -Path $SrcDir -Destination "$DistDir\package\" -Recurse
Copy-Item -Path $HandlerFile -Destination "$DistDir\package\"

# Step 3: Install dependencies
Write-Info "`nStep 3: Installing dependencies"
Set-Location "$DistDir\package"
pip install -r $RequirementsFile -t . --upgrade --quiet

# Step 4: Create deployment package using PowerShell
Write-Info "`nStep 4: Creating deployment package"
$zipFile = "$DistDir\agent2a-lambda.zip"

# Remove old zip if exists
if (Test-Path $zipFile) {
    Remove-Item $zipFile
}

# Create zip using PowerShell Compress-Archive.
# Use package as the working directory so files land at archive root (no leading "package/" folder),
# which keeps the Lambda handler importable as `handler_i129`.
Push-Location "$DistDir\package"
Get-ChildItem -Recurse |
    Where-Object { $_.Name -notlike "*.pyc" -and $_.Name -ne "__pycache__" } |
    Compress-Archive -DestinationPath $zipFile -CompressionLevel Optimal
Pop-Location

Write-Success "[OK] Created deployment package: $('{0:N2}' -f ((Get-Item $zipFile).Length / 1MB)) MB"

# Step 5: Check if Lambda function exists
Write-Info "`nStep 5: Checking Lambda function"
try {
    $null = aws lambda get-function --function-name $FunctionName --region $Region 2>&1
    $functionExists = $true
    Write-Info "Lambda function exists, updating code..."
} catch {
    $functionExists = $false
    Write-Info "Lambda function does not exist, creating..."
}

if ($functionExists) {
    # Update function code
    Write-Info "Uploading to Lambda..."
    aws lambda update-function-code `
        --function-name $FunctionName `
        --zip-file "fileb://$zipFile" `
        --region $Region | Out-Null

    # Wait until the code update completes to avoid ResourceConflictException on configuration update
    aws lambda wait function-updated `
        --function-name $FunctionName `
        --region $Region | Out-Null

    Write-Success "[OK] Lambda function code updated"
} else {
    # Get AWS account ID
    $accountId = aws sts get-caller-identity --query Account --output text

    # Create IAM role if needed
    $roleName = "lambda-agent2a-execution-role"
    $roleArn = "arn:aws:iam::${accountId}:role/${roleName}"

    # Check if role exists
    try {
        aws iam get-role --role-name $roleName 2>&1 | Out-Null
    } catch {
        Write-Info "Creating IAM role..."

        # Create trust policy
        $trustPolicy = @{
            Version = "2012-10-17"
            Statement = @(
                @{
                    Effect = "Allow"
                    Principal = @{ Service = "lambda.amazonaws.com" }
                    Action = "sts:AssumeRole"
                }
            )
        } | ConvertTo-Json -Depth 10

        $trustPolicy | Out-File -FilePath "$DistDir\trust-policy.json"

        aws iam create-role `
            --role-name $roleName `
            --assume-role-policy-document "file://$DistDir/trust-policy.json" | Out-Null

        # Attach policies
        aws iam attach-role-policy `
            --role-name $roleName `
            --policy-arn "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"

        aws iam attach-role-policy `
            --role-name $roleName `
            --policy-arn "arn:aws:iam::aws:policy/AmazonS3FullAccess"

        Write-Success "[OK] IAM role created"
        Start-Sleep -Seconds 10  # Wait for role to propagate
    }

    # Create Lambda function
    Write-Info "Creating Lambda function..."
    aws lambda create-function `
        --function-name $FunctionName `
        --runtime $RUNTIME `
        --role $roleArn `
        --handler "handler_vision_only.handler" `
        --zip-file "fileb://$zipFile" `
        --timeout $TIMEOUT `
        --memory-size $MEMORY `
        --region $Region `
        --environment "Variables={AGENT2A_S3_OUTPUT_BUCKET=agent1-output,AGENT2A_S3_STAGING_BUCKET=agent1-staging,AGENT2A_S3_QUARANTINE_BUCKET=agent1-quarantine,AGENT2A_LOG_LEVEL=INFO}" | Out-Null

    Write-Success "[OK] Lambda function created"
}

# Step 6: Update function configuration
Write-Info "`nStep 6: Updating function configuration"
aws lambda update-function-configuration `
    --function-name $FunctionName `
    --handler "handler_vision_only.handler" `
    --timeout $TIMEOUT `
    --memory-size $MEMORY `
    --region $Region | Out-Null

Write-Success "[OK] Configuration updated"

# Step 7: Add S3 trigger (if not exists)
Write-Info "`nStep 7: Configuring S3 trigger"
$bucketName = "agent1-output"

# Check if permission exists
try {
    $policy = aws lambda get-policy --function-name $FunctionName --region $Region 2>&1
    if ($policy -notlike "*s3.amazonaws.com*") {
        throw "No S3 permission"
    }
    Write-Info "S3 permission already exists"
} catch {
    # Add permission for S3 to invoke Lambda
    aws lambda add-permission `
        --function-name $FunctionName `
        --statement-id "s3-trigger-permission" `
        --action "lambda:InvokeFunction" `
        --principal "s3.amazonaws.com" `
        --source-arn "arn:aws:s3:::$bucketName" `
        --region $Region | Out-Null

    Write-Success "[OK] S3 trigger permission added"
}

# Step 8: Clean up
Write-Info "`nStep 8: Cleaning up"
Remove-Item -Path $DistDir -Recurse -Force

# Summary
Write-Success "`n====================================="
Write-Success "[SUCCESS] Agent 2A Deployment Complete!"
Write-Success "====================================="
Write-Host ""
Write-Host "Lambda Function: $FunctionName"
Write-Host "Region: $Region"
Write-Host "Runtime: $RUNTIME"
Write-Host "Memory: $($MEMORY)MB"
Write-Host "Timeout: $($TIMEOUT)s"
Write-Host ""
Write-Info "Next Steps:"
Write-Host "1. Configure S3 bucket notification to trigger Lambda on manifest.json upload"
Write-Host "2. Test with: aws lambda invoke --function-name $FunctionName output.json"
Write-Host "3. View logs: aws logs tail /aws/lambda/$FunctionName --follow"
Write-Host ""
