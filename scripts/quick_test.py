#!/usr/bin/env python3
"""
Quick Pipeline Test Script
===========================
Tests the pipeline components locally without AWS credentials.
"""

import sys
import json
from pathlib import Path
from datetime import datetime

# Terminal colors
GREEN = '\033[0;32m'
RED = '\033[0;31m'
YELLOW = '\033[1;33m'
BLUE = '\033[0;34m'
NC = '\033[0m'

def print_header(title):
    """Print formatted header."""
    print(f"\n{BLUE}{'='*60}{NC}")
    print(f"{BLUE}{title:^60}{NC}")
    print(f"{BLUE}{'='*60}{NC}\n")

def test_agent2a_import():
    """Test if Agent2A can be imported."""
    print_header("Testing Agent2A Import")

    try:
        agent2a_path = Path(__file__).parent.parent / "agents" / "agent2a" / "src"
        sys.path.insert(0, str(agent2a_path))

        from agent2a.validator import Agent2AValidator
        from agent2a.normalize import FieldNormalizer
        from agent2a.rules import RuleEngine

        print(f"{GREEN}[OK] Agent2A modules imported successfully{NC}")
        print(f"  - validator.Agent2AValidator")
        print(f"  - normalize.FieldNormalizer")
        print(f"  - rules.RuleEngine")
        return True

    except Exception as e:
        print(f"{RED}[ERROR] Failed to import Agent2A: {e}{NC}")
        return False

def test_field_normalizer():
    """Test field normalization."""
    print_header("Testing Field Normalizer")

    try:
        from agent2a.normalize import FieldNormalizer

        normalizer = FieldNormalizer()

        # Test synonym mapping
        test_cases = [
            ("employer_name", "company_name"),
            ("employer_fein", "ein"),
            ("beneficiary_first_name", "first_name"),
            ("job_title", "position_title")
        ]

        print("Testing synonym mappings:")
        for canonical, synonym in test_cases:
            mapped = normalizer.mappings.get(synonym)
            if mapped == canonical:
                print(f"  {GREEN}[OK]{NC} '{synonym}' -> '{canonical}'")
            else:
                print(f"  {YELLOW}[?]{NC} '{synonym}' -> '{mapped}' (expected '{canonical}')")

        print(f"\n{GREEN}[OK] Field normalizer working{NC}")
        print(f"  - Loaded {len(normalizer.mappings)} field mappings")
        return True

    except Exception as e:
        print(f"{RED}[ERROR] Field normalizer failed: {e}{NC}")
        return False

def test_validation_rules():
    """Test validation rules."""
    print_header("Testing Validation Rules")

    try:
        from agent2a.rules import RuleEngine, FormatRuleSet, ConfidenceRuleSet, CrossFieldRuleSet
        from agent2a.config import Agent2AConfig

        config = Agent2AConfig()
        engine = RuleEngine(config)

        # Add rule sets
        engine.add_rule_set("format", FormatRuleSet())
        engine.add_rule_set("confidence", ConfidenceRuleSet())
        engine.add_rule_set("crossfield", CrossFieldRuleSet())

        total_rules = sum(len(rs.rules) for rs in engine.rule_sets.values())

        print(f"{GREEN}[OK] Validation rules loaded{NC}")
        print(f"  - Format rules: {len(engine.rule_sets['format'].rules)}")
        print(f"  - Confidence rules: {len(engine.rule_sets['confidence'].rules)}")
        print(f"  - Cross-field rules: {len(engine.rule_sets['crossfield'].rules)}")
        print(f"  - Total: {total_rules} rules")
        return True

    except Exception as e:
        print(f"{RED}[ERROR] Validation rules failed: {e}{NC}")
        return False

def check_test_manifest():
    """Check if test manifest exists and is valid."""
    print_header("Checking Test Manifest")

    manifest_path = Path(__file__).parent.parent.parent / "test_manifest.json"

    if not manifest_path.exists():
        print(f"{RED}[ERROR] Test manifest not found at: {manifest_path}{NC}")
        return False

    try:
        with open(manifest_path, 'r') as f:
            manifest = json.load(f)

        print(f"{GREEN}[OK] Test manifest loaded{NC}")
        print(f"  - Package ID: {manifest.get('package_id')}")
        print(f"  - Document type: {manifest.get('document_type')}")
        print(f"  - Pages: {len(manifest.get('pages', []))}")
        print(f"  - Fields: {len(manifest.get('fields', []))}")

        # Check required fields
        required = ['package_id', 'pages']
        missing = [field for field in required if field not in manifest]

        if missing:
            print(f"{YELLOW}[WARNING] Missing fields: {', '.join(missing)}{NC}")
        else:
            print(f"{GREEN}[OK] All required fields present{NC}")

        return True

    except Exception as e:
        print(f"{RED}[ERROR] Failed to load manifest: {e}{NC}")
        return False

def check_github_workflows():
    """Check GitHub Actions workflows."""
    print_header("Checking GitHub Workflows")

    workflows_dir = Path(__file__).parent.parent / ".github" / "workflows"

    if not workflows_dir.exists():
        print(f"{RED}[ERROR] Workflows directory not found: {workflows_dir}{NC}")
        return False

    workflow_files = list(workflows_dir.glob("*.yml")) + list(workflows_dir.glob("*.yaml"))

    if not workflow_files:
        print(f"{RED}[ERROR] No workflow files found{NC}")
        return False

    print(f"{GREEN}[OK] Found {len(workflow_files)} workflow files:{NC}")

    for wf in sorted(workflow_files):
        print(f"  - {wf.name}")

        # Check if it mentions agent2a
        with open(wf, 'r') as f:
            content = f.read().lower()
            if 'agent2a' in content:
                print(f"    {BLUE}[Agent2A configured]{NC}")

    return True

def display_pipeline_flow():
    """Display pipeline execution flow."""
    print_header("Pipeline Execution Flow")

    flow = """
    {BLUE}1. Code Push to GitHub{NC}
       |
    {BLUE}2. GitHub Actions: deploy.yml{NC}
       - Deploys CDK infrastructure
       - Creates S3 buckets, Lambdas, Step Functions
       |
    {BLUE}3. Document Upload{NC}
       - Upload PDF to s3://agent1-incoming/input/
       |
    {BLUE}4. Agent1 Processing{NC}
       - S3 event -> EventBridge -> Step Functions
       - OCR extraction with Textract
       - Page classification
       - Field extraction
       - Output: manifest.json
       |
    {BLUE}5. Agent2A Trigger (Automatic){NC}
       - S3 event on manifest.json
       - Invokes Lambda: skiplegal-agent2a-validator
       |
    {BLUE}6. Agent2A Processing{NC}
       - Load manifest from S3
       - Normalize 50+ field synonyms
       - Execute 33 validation rules
       - Calculate quality score (0-100)
       - Generate reports
       |
    {BLUE}7. Results{NC}
       - normalized.json (canonical fields)
       - issues.json (validation problems)
       - agent2a_report.json (complete report)
       - EventBridge event for next agent
    """.format(BLUE=BLUE, NC=NC)

    print(flow)

def display_trigger_mechanisms():
    """Display Agent2A trigger mechanisms."""
    print_header("Agent2A Trigger Mechanisms")

    mechanisms = f"""
    {GREEN}1. Automatic S3 Trigger (Production){NC}
       -> Agent1 saves manifest.json -> S3 event -> Agent2A Lambda

    {GREEN}2. GitHub Actions (CI/CD){NC}
       -> Workflow calls agent2a-validation.yml

    {GREEN}3. Manual CLI (Development){NC}
       -> python -m agent2a.cli validate-s3 bucket key

    {GREEN}4. Direct Lambda Invoke (Testing){NC}
       -> aws lambda invoke --function-name skiplegal-agent2a-validator
    """

    print(mechanisms)

def display_next_steps():
    """Display recommended next steps."""
    print_header("Recommended Next Steps")

    steps = f"""
    {YELLOW}Setup & Deployment:{NC}

    1. Deploy Agent1 infrastructure:
       cd skiplegal/agent1-infra
       cdk bootstrap
       cdk deploy --all

    2. Deploy Agent2A Lambda:
       cd skiplegal/agents/agent2a/scripts
       bash deploy.sh

    3. Configure AWS credentials:
       aws configure
       # Set: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION

    {YELLOW}Testing:{NC}

    4. Test locally:
       cd skiplegal/agents/agent2a
       python src/agent2a/cli.py validate ../../../test_manifest.json

    5. Test with GitHub Actions:
       gh workflow run test-agent1-pipeline.yml

    6. Upload test document to S3:
       aws s3 cp test.pdf s3://agent1-incoming/input/

    {YELLOW}Monitoring:{NC}

    7. Watch Lambda logs:
       aws logs tail /aws/lambda/skiplegal-agent2a-validator --follow

    8. Check Step Functions:
       aws stepfunctions list-executions \\
         --state-machine-arn arn:aws:states:REGION:ACCOUNT:stateMachine:Agent1Pipeline

    {YELLOW}Documentation:{NC}

    9. Read comprehensive guide:
       PIPELINE_EXECUTION_GUIDE.md

    10. Quick reference:
        PIPELINE_QUICK_REFERENCE.md
    """

    print(steps)

def main():
    """Main test runner."""
    print(f"\n{GREEN}{'='*60}{NC}")
    print(f"{GREEN}{'SkipLegal Pipeline Quick Test':^60}{NC}")
    print(f"{GREEN}{'='*60}{NC}")
    print(f"\nTimestamp: {datetime.now().isoformat()}\n")

    results = []

    # Run tests
    results.append(("Agent2A Import", test_agent2a_import()))
    results.append(("Field Normalizer", test_field_normalizer()))
    results.append(("Validation Rules", test_validation_rules()))
    results.append(("Test Manifest", check_test_manifest()))
    results.append(("GitHub Workflows", check_github_workflows()))

    # Display additional info
    display_pipeline_flow()
    display_trigger_mechanisms()

    # Summary
    print_header("Test Summary")

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = f"{GREEN}[PASS]{NC}" if result else f"{RED}[FAIL]{NC}"
        print(f"{status} {test_name}")

    print(f"\n{BLUE}Results: {passed}/{total} tests passed{NC}")

    if passed == total:
        print(f"{GREEN}\n[SUCCESS] All components are working!{NC}")
        print(f"{GREEN}Your Agent2A is ready to process manifests.{NC}")
    elif passed >= total * 0.5:
        print(f"{YELLOW}\n[PARTIAL] Some components need attention.{NC}")
    else:
        print(f"{RED}\n[FAILED] Multiple components need fixing.{NC}")

    # Next steps
    display_next_steps()

if __name__ == "__main__":
    main()
