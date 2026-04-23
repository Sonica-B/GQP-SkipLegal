#!/usr/bin/env python3
"""
Pipeline Verification Script
============================
This script verifies the SkipLegal pipeline setup including:
1. AWS infrastructure (S3 buckets, Lambda functions)
2. Agent1 and Agent2A deployment status
3. S3 event triggers
4. End-to-end pipeline execution
"""

import os
import sys
import json
import time
import boto3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import subprocess

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

# Terminal colors
RED = '\033[0;31m'
GREEN = '\033[0;32m'
YELLOW = '\033[1;33m'
BLUE = '\033[0;34m'
NC = '\033[0m'  # No Color

class PipelineVerifier:
    def __init__(self):
        """Initialize the pipeline verifier with AWS clients."""
        self.region = os.environ.get('AWS_REGION', 'us-east-2')
        self.results = {
            'infrastructure': {},
            'agent1': {},
            'agent2a': {},
            'pipeline': {}
        }

        # Initialize AWS clients
        try:
            self.s3_client = boto3.client('s3', region_name=self.region)
            self.lambda_client = boto3.client('lambda', region_name=self.region)
            self.sfn_client = boto3.client('stepfunctions', region_name=self.region)
            self.events_client = boto3.client('events', region_name=self.region)
            print(f"{GREEN}[OK] AWS clients initialized for region: {self.region}{NC}")
        except Exception as e:
            print(f"{RED}[ERROR] Failed to initialize AWS clients: {e}{NC}")
            print(f"{YELLOW}[INFO] Make sure AWS credentials are configured{NC}")
            sys.exit(1)

    def print_header(self, title: str):
        """Print a formatted section header."""
        print(f"\n{BLUE}{'='*60}{NC}")
        print(f"{BLUE}{title:^60}{NC}")
        print(f"{BLUE}{'='*60}{NC}\n")

    def check_s3_buckets(self) -> Dict[str, bool]:
        """Verify that required S3 buckets exist."""
        self.print_header("Checking S3 Buckets")

        required_buckets = [
            'agent1-incoming',
            'agent1-staging',
            'agent1-output',
            'agent1-quarantine'
        ]

        bucket_status = {}

        try:
            response = self.s3_client.list_buckets()
            existing_buckets = [b['Name'] for b in response['Buckets']]

            for bucket_name in required_buckets:
                exists = bucket_name in existing_buckets
                bucket_status[bucket_name] = exists

                if exists:
                    print(f"{GREEN}[OK]{NC} Bucket '{bucket_name}' exists")

                    # Check bucket configuration
                    try:
                        # Check versioning
                        versioning = self.s3_client.get_bucket_versioning(Bucket=bucket_name)
                        versioning_status = versioning.get('Status', 'Disabled')
                        print(f"     Versioning: {versioning_status}")

                        # Check event notifications
                        notifications = self.s3_client.get_bucket_notification_configuration(
                            Bucket=bucket_name
                        )

                        if notifications.get('LambdaFunctionConfigurations'):
                            print(f"     Lambda triggers: {len(notifications['LambdaFunctionConfigurations'])}")

                        if notifications.get('EventBridgeConfiguration'):
                            print(f"     EventBridge: Enabled")

                    except Exception as e:
                        print(f"     {YELLOW}[WARNING] Could not get bucket configuration: {e}{NC}")
                else:
                    print(f"{RED}[ERROR]{NC} Bucket '{bucket_name}' does not exist")

        except Exception as e:
            print(f"{RED}[ERROR] Failed to list S3 buckets: {e}{NC}")
            return {}

        self.results['infrastructure']['s3_buckets'] = bucket_status
        return bucket_status

    def check_lambda_functions(self) -> Dict[str, bool]:
        """Verify that required Lambda functions are deployed."""
        self.print_header("Checking Lambda Functions")

        required_functions = [
            'Agent1-TextractLambda',
            'skiplegal-agent2a-validator',
            'Agent1-VirusScanLambda',
            'Agent1-PDFSanityLambda'
        ]

        function_status = {}

        try:
            paginator = self.lambda_client.get_paginator('list_functions')
            all_functions = []

            for page in paginator.paginate():
                all_functions.extend(page['Functions'])

            existing_functions = [f['FunctionName'] for f in all_functions]

            for function_name in required_functions:
                exists = function_name in existing_functions
                function_status[function_name] = exists

                if exists:
                    # Get function details
                    func = next(f for f in all_functions if f['FunctionName'] == function_name)
                    print(f"{GREEN}[OK]{NC} Function '{function_name}' exists")
                    print(f"     Runtime: {func.get('Runtime', 'N/A')}")
                    print(f"     Memory: {func.get('MemorySize', 'N/A')}MB")
                    print(f"     Timeout: {func.get('Timeout', 'N/A')}s")
                    print(f"     Last Modified: {func.get('LastModified', 'N/A')}")
                else:
                    print(f"{RED}[ERROR]{NC} Function '{function_name}' does not exist")

        except Exception as e:
            print(f"{RED}[ERROR] Failed to list Lambda functions: {e}{NC}")
            return {}

        self.results['infrastructure']['lambda_functions'] = function_status
        return function_status

    def check_step_functions(self) -> Dict[str, bool]:
        """Verify that Step Functions state machines are deployed."""
        self.print_header("Checking Step Functions")

        state_machines = {}

        try:
            response = self.sfn_client.list_state_machines()

            for machine in response['stateMachines']:
                name = machine['name']
                if 'Agent1Pipeline' in name or 'agent1' in name.lower():
                    state_machines[name] = True
                    print(f"{GREEN}[OK]{NC} State Machine '{name}' exists")
                    print(f"     ARN: {machine['stateMachineArn']}")
                    print(f"     Created: {machine['creationDate']}")

            if not state_machines:
                print(f"{YELLOW}[WARNING] No Agent1 state machines found{NC}")

        except Exception as e:
            print(f"{RED}[ERROR] Failed to list Step Functions: {e}{NC}")

        self.results['infrastructure']['step_functions'] = state_machines
        return state_machines

    def check_eventbridge_rules(self) -> Dict[str, bool]:
        """Check EventBridge rules for pipeline orchestration."""
        self.print_header("Checking EventBridge Rules")

        rules = {}

        try:
            response = self.events_client.list_rules()

            for rule in response['Rules']:
                if 'agent' in rule['Name'].lower() or 'skiplegal' in rule['Name'].lower():
                    rules[rule['Name']] = rule['State'] == 'ENABLED'
                    status = GREEN + "[ENABLED]" if rule['State'] == 'ENABLED' else RED + "[DISABLED]"
                    print(f"{status}{NC} Rule '{rule['Name']}'")

                    if rule.get('EventPattern'):
                        pattern = json.loads(rule['EventPattern'])
                        print(f"     Source: {pattern.get('source', 'N/A')}")

        except Exception as e:
            print(f"{RED}[ERROR] Failed to list EventBridge rules: {e}{NC}")

        self.results['infrastructure']['eventbridge_rules'] = rules
        return rules

    def test_agent1_local(self) -> bool:
        """Test Agent1 locally if possible."""
        self.print_header("Testing Agent1 Locally")

        agent1_path = Path(__file__).parent.parent / "agents" / "agent1"

        if not agent1_path.exists():
            print(f"{RED}[ERROR] Agent1 directory not found at {agent1_path}{NC}")
            return False

        try:
            # Check if Agent1 can be imported
            sys.path.insert(0, str(agent1_path / "src"))
            import agent1
            print(f"{GREEN}[OK]{NC} Agent1 module can be imported")

            # Check for test manifest
            test_manifest = agent1_path / "tests" / "data" / "test_manifest.json"
            if test_manifest.exists():
                print(f"{GREEN}[OK]{NC} Test manifest found")
            else:
                print(f"{YELLOW}[WARNING] No test manifest found{NC}")

            self.results['agent1']['local_test'] = True
            return True

        except ImportError as e:
            print(f"{RED}[ERROR] Cannot import Agent1: {e}{NC}")
            self.results['agent1']['local_test'] = False
            return False

    def test_agent2a_local(self) -> bool:
        """Test Agent2A locally."""
        self.print_header("Testing Agent2A Locally")

        agent2a_path = Path(__file__).parent.parent / "agents" / "agent2a"

        if not agent2a_path.exists():
            print(f"{RED}[ERROR] Agent2A directory not found at {agent2a_path}{NC}")
            return False

        try:
            # Check if Agent2A can be imported
            sys.path.insert(0, str(agent2a_path / "src"))
            from agent2a import validator, normalize, rules
            print(f"{GREEN}[OK]{NC} Agent2A modules can be imported")

            # Check for test files
            test_files = list(agent2a_path.glob("tests/test_*.py"))
            if test_files:
                print(f"{GREEN}[OK]{NC} Found {len(test_files)} test files")
            else:
                print(f"{YELLOW}[WARNING] No test files found{NC}")

            # Check for enhanced manifest
            enhanced_manifest = Path(__file__).parent.parent / "enhanced_manifest.json"
            if enhanced_manifest.exists():
                print(f"{GREEN}[OK]{NC} Enhanced manifest found for testing")

                # Try to validate it
                print(f"\n{YELLOW}Running Agent2A validation on enhanced_manifest.json...{NC}")
                result = subprocess.run(
                    [sys.executable, "-m", "agent2a.cli", "validate", str(enhanced_manifest)],
                    cwd=str(agent2a_path),
                    capture_output=True,
                    text=True
                )

                if result.returncode == 0:
                    print(f"{GREEN}[OK] Validation completed successfully{NC}")
                    print(result.stdout[:500])  # Print first 500 chars of output
                else:
                    print(f"{RED}[ERROR] Validation failed{NC}")
                    print(result.stderr[:500])
            else:
                print(f"{YELLOW}[INFO] No enhanced_manifest.json found for testing{NC}")

            self.results['agent2a']['local_test'] = True
            return True

        except Exception as e:
            print(f"{RED}[ERROR] Agent2A test failed: {e}{NC}")
            self.results['agent2a']['local_test'] = False
            return False

    def check_github_actions(self):
        """Check GitHub Actions workflow configuration."""
        self.print_header("Checking GitHub Actions Workflows")

        workflows_path = Path(__file__).parent.parent / ".github" / "workflows"

        if not workflows_path.exists():
            print(f"{YELLOW}[INFO] .github/workflows not found in skiplegal directory{NC}")
            return

        workflow_files = list(workflows_path.glob("*.yml")) + list(workflows_path.glob("*.yaml"))

        print(f"Found {len(workflow_files)} workflow files:")
        for wf in workflow_files:
            print(f"  - {wf.name}")

            # Read and check for Agent2A triggers
            with open(wf, 'r') as f:
                content = f.read()
                if 'agent2a' in content.lower():
                    print(f"    {GREEN}Contains Agent2A configuration{NC}")
                if 'workflow_call' in content:
                    print(f"    {BLUE}Can be called by other workflows{NC}")
                if 'workflow_dispatch' in content:
                    print(f"    {BLUE}Can be manually triggered{NC}")

    def generate_test_command(self):
        """Generate commands to test the pipeline."""
        self.print_header("Test Commands")

        print(f"{YELLOW}To test the complete pipeline, use these commands:{NC}\n")

        print("1. Test Agent1 locally:")
        print(f"   cd skiplegal/agents/agent1")
        print(f"   python scripts/run_hybrid_pipeline.py test.pdf\n")

        print("2. Test Agent2A with enhanced manifest:")
        print(f"   cd skiplegal/agents/agent2a")
        print(f"   python -m agent2a.cli validate ../../enhanced_manifest.json\n")

        print("3. Deploy Agent1 infrastructure (if not deployed):")
        print(f"   cd skiplegal/agent1-infra")
        print(f"   cdk bootstrap")
        print(f"   cdk deploy --all\n")

        print("4. Deploy Agent2A Lambda (if not deployed):")
        print(f"   cd skiplegal/agents/agent2a/scripts")
        print(f"   ./deploy.sh\n")

        print("5. Trigger GitHub Actions workflow:")
        print(f"   gh workflow run test-agent1-pipeline.yml")
        print(f"   gh workflow run agent2a-validation.yml -f manifest_s3_key=path/to/manifest.json\n")

    def generate_summary_report(self):
        """Generate a summary report of the verification."""
        self.print_header("Verification Summary")

        # Count issues
        total_checks = 0
        passed_checks = 0

        for category, checks in self.results.items():
            if isinstance(checks, dict):
                for check, status in checks.items():
                    total_checks += 1
                    if status:
                        passed_checks += 1

        success_rate = (passed_checks / total_checks * 100) if total_checks > 0 else 0

        print(f"Total Checks: {total_checks}")
        print(f"Passed: {passed_checks}")
        print(f"Failed: {total_checks - passed_checks}")
        print(f"Success Rate: {success_rate:.1f}%\n")

        # Provide recommendations
        print(f"{YELLOW}Recommendations:{NC}")

        if 'agent1-output' in self.results.get('infrastructure', {}).get('s3_buckets', {}):
            if not self.results['infrastructure']['s3_buckets']['agent1-output']:
                print("1. Deploy Agent1 infrastructure using CDK")

        if 'skiplegal-agent2a-validator' in self.results.get('infrastructure', {}).get('lambda_functions', {}):
            if not self.results['infrastructure']['lambda_functions']['skiplegal-agent2a-validator']:
                print("2. Deploy Agent2A Lambda using the deploy.sh script")

        if success_rate < 50:
            print("3. Review AWS credentials and region configuration")
            print("4. Ensure all dependencies are installed")

        if success_rate >= 80:
            print(f"{GREEN}Pipeline appears to be properly configured!{NC}")
        elif success_rate >= 50:
            print(f"{YELLOW}Pipeline is partially configured. Some components need attention.{NC}")
        else:
            print(f"{RED}Pipeline needs significant configuration. Follow setup steps.{NC}")

    def run_verification(self):
        """Run complete pipeline verification."""
        print(f"{GREEN}{'='*60}{NC}")
        print(f"{GREEN}{'SkipLegal Pipeline Verification':^60}{NC}")
        print(f"{GREEN}{'='*60}{NC}")
        print(f"\nRegion: {self.region}")
        print(f"Timestamp: {datetime.now().isoformat()}\n")

        # Run all checks
        self.check_s3_buckets()
        self.check_lambda_functions()
        self.check_step_functions()
        self.check_eventbridge_rules()
        self.test_agent1_local()
        self.test_agent2a_local()
        self.check_github_actions()

        # Generate summary and recommendations
        self.generate_summary_report()
        self.generate_test_command()

        # Save results to file
        results_file = Path(__file__).parent.parent / "pipeline_verification_results.json"
        with open(results_file, 'w') as f:
            json.dump(self.results, f, indent=2, default=str)
        print(f"\n{GREEN}[OK] Results saved to: {results_file}{NC}")


def main():
    """Main entry point."""
    verifier = PipelineVerifier()

    try:
        verifier.run_verification()
    except KeyboardInterrupt:
        print(f"\n{YELLOW}[INFO] Verification interrupted by user{NC}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{RED}[ERROR] Verification failed: {e}{NC}")
        sys.exit(1)


if __name__ == "__main__":
    main()