#!/usr/bin/env python3
"""
Command-line interface for Agent 2A.

This module provides a CLI for local development, testing, and
debugging of the Agent 2A validation pipeline.
"""

import os
import sys
import json
import logging
import argparse
from pathlib import Path
from typing import Optional
import pprint

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agent2a.validator import Agent2AValidator
from agent2a.config import Agent2AConfig
from agent2a.loader import ManifestLoader

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def validate_local(args):
    """Run validation on a local manifest file."""
    manifest_path = Path(args.manifest)

    if not manifest_path.exists():
        print(f"Error: Manifest file not found: {manifest_path}")
        sys.exit(1)

    print(f"\n[SEARCH] Validating manifest: {manifest_path}")
    print("=" * 60)

    # Initialize validator with custom config if provided
    config = Agent2AConfig()
    if args.config:
        config = Agent2AConfig.from_env_file(args.config)

    # Override with CLI options
    if args.strict:
        config.VALIDATION_STRICTNESS = "STRICT"
        config.GATE_ALLOW_CRITICAL = False
        config.GATE_MAX_MAJOR_ISSUES = 0
    elif args.lenient:
        config.VALIDATION_STRICTNESS = "LENIENT"
        config.GATE_ALLOW_CRITICAL = True
        config.GATE_MAX_MAJOR_ISSUES = 10

    if args.no_events:
        config.EMIT_EVENTS = False

    validator = Agent2AValidator(config)

    try:
        # Run validation
        report, results = validator.validate_local(str(manifest_path))

        # Display results
        print(f"\n[OK] Validation Complete!")
        print(f"Package ID: {report.package_id}")
        print(f"Score: {report.score:.1f}/100")
        print(f"Status: {'PASS' if report.pass_gate else 'FAIL'}")
        print(f"Requires Review: {'Yes' if report.requires_review else 'No'}")

        # Display metrics
        print(f"\n[STATISTICS] Metrics:")
        print(f"  Fields Extracted: {report.metrics.fields_extracted}")
        print(f"  Fields Normalized: {report.metrics.fields_normalized}")
        print(f"  Field Coverage: {report.metrics.field_coverage_percent:.1f}%")
        print(f"  Average Confidence: {report.metrics.avg_confidence:.2f}")

        # Display issues summary
        print(f"\n[WARNING] Issues Summary:")
        print(f"  Total: {report.metrics.total_issues}")
        print(f"  Critical: {report.metrics.critical_count}")
        print(f"  Major: {report.metrics.major_count}")
        print(f"  Minor: {report.metrics.minor_count}")
        print(f"  Info: {report.metrics.info_count}")

        # Display recommendations
        if report.recommendations:
            print(f"\n[TIP] Recommendations:")
            for i, rec in enumerate(report.recommendations, 1):
                print(f"  {i}. {rec}")

        # Show detailed issues if requested
        if args.verbose or not report.pass_gate:
            issues = results.get("issues", [])
            if issues:
                print(f"\n[SEARCH] Detailed Issues:")
                for issue in issues[:args.max_issues]:
                    print(f"\n  [{issue['severity']}] {issue['code']}")
                    print(f"  Message: {issue['message']}")
                    if issue.get('field'):
                        print(f"  Field: {issue['field']}")
                    if issue.get('suggestion'):
                        print(f"  Suggestion: {issue['suggestion']}")

                if len(issues) > args.max_issues:
                    print(f"\n  ... and {len(issues) - args.max_issues} more issues")

        # Save output if requested
        if args.output:
            output_path = Path(args.output)
            output_data = {
                "report": report.model_dump(mode='json'),
                "canonical": results.get("canonical"),
                "issues": results.get("issues"),
                "evidence": results.get("evidence")
            }

            with open(output_path, 'w') as f:
                json.dump(output_data, f, indent=2, default=str)
            print(f"\n[SAVE] Full results saved to: {output_path}")

        # Exit with appropriate code
        sys.exit(0 if report.pass_gate else 1)

    except Exception as e:
        print(f"\n[ERROR] Validation failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(2)


def validate_s3(args):
    """Run validation on an S3 manifest."""
    # Initialize validator
    config = Agent2AConfig()
    if args.config:
        config = Agent2AConfig.from_env_file(args.config)

    validator = Agent2AValidator(config)

    try:
        # Run validation
        report, output_uris = validator.validate_package(args.bucket, args.key)

        if hasattr(args, 'output_format') and args.output_format == 'json':
            # JSON output for CI/CD pipelines
            output = {
                "package_id": report.package_id,
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "metrics": {
                    "total_issues": report.metrics.total_issues,
                    "critical_count": report.metrics.critical_count,
                    "major_count": report.metrics.major_count,
                    "minor_count": report.metrics.minor_count,
                    "fields_normalized": report.metrics.fields_normalized,
                    "fields_missing": report.metrics.fields_missing
                },
                "recommendations": report.recommendations,
                "output_files": output_uris
            }
            print(json.dumps(output))
        else:
            # Human-readable output
            print(f"\n[SEARCH] Validating S3 manifest: s3://{args.bucket}/{args.key}")
            print("=" * 60)
            print(f"\n[OK] Validation Complete!")
            print(f"Package ID: {report.package_id}")
            print(f"Score: {report.score:.1f}/100")
            print(f"Status: {'PASS' if report.pass_gate else 'FAIL'}")
            print(f"\n[FILES] Output Files:")
            for name, uri in output_uris.items():
                print(f"  {name}: {uri}")

        sys.exit(0 if report.pass_gate else 1)

    except Exception as e:
        if hasattr(args, 'output_format') and args.output_format == 'json':
            # JSON error output
            error_output = {
                "error": str(e),
                "score": 0,
                "pass_gate": False
            }
            print(json.dumps(error_output))
        else:
            print(f"\n[ERROR] Validation failed: {e}")
            if args.verbose:
                import traceback
                traceback.print_exc()
        sys.exit(2)


def show_rules(args):
    """Display available validation rules."""
    config = Agent2AConfig()
    validator = Agent2AValidator(config)

    enabled_rules = validator.rule_engine.get_enabled_rules()

    print(f"\n[LIST] Available Validation Rules")
    print("=" * 60)
    print(f"Total: {len(enabled_rules)} rules enabled")

    # Group rules by set
    rule_sets = {}
    for rule_path in enabled_rules:
        set_name = rule_path.split('.')[0]
        if set_name not in rule_sets:
            rule_sets[set_name] = []
        rule_sets[set_name].append(rule_path)

    for set_name, rules in rule_sets.items():
        print(f"\n{set_name.upper()} Rules ({len(rules)}):")
        for rule in sorted(rules):
            print(f"  • {rule}")


def show_config(args):
    """Display current configuration."""
    config = Agent2AConfig()
    if args.config:
        config = Agent2AConfig.from_env_file(args.config)

    print(f"\n[SETTINGS] Agent 2A Configuration")
    print("=" * 60)

    config_dict = config.to_dict()
    for key, value in config_dict.items():
        print(f"{key}: {value}")


def test_loader(args):
    """Test manifest loading and extraction."""
    manifest_path = Path(args.manifest)

    if not manifest_path.exists():
        print(f"Error: Manifest file not found: {manifest_path}")
        sys.exit(1)

    print(f"\n[FILES] Testing manifest loader: {manifest_path}")
    print("=" * 60)

    loader = ManifestLoader()

    # Load manifest
    manifest = loader.load_manifest_from_file(str(manifest_path))

    # Validate structure
    is_valid, errors = loader.validate_manifest_structure(manifest)
    print(f"\n[OK] Structure Valid: {is_valid}")
    if errors:
        print("Errors:")
        for error in errors:
            print(f"  • {error}")

    # Extract key-values
    key_values = list(loader.extract_key_values(manifest))
    print(f"\n[NOTE] Key-Value Pairs: {len(key_values)}")

    if args.verbose and key_values:
        print("\nSample Key-Values (first 5):")
        for kv in key_values[:5]:
            print(f"  • {kv['key']}: {kv['value'][:50]}... (conf: {kv['confidence']:.2f})")

    # Show metadata
    metadata = loader.get_metadata(manifest)
    if metadata:
        print(f"\n[LIST] Metadata:")
        pprint.pprint(metadata, indent=2, depth=2)

    # Show completeness
    completeness = loader.get_completeness_info(manifest)
    if completeness:
        print(f"\n[OK] Completeness:")
        print(f"  Score: {completeness.get('completeness_score', 0):.2f}")
        if completeness.get('missing_documents'):
            print(f"  Missing: {', '.join(completeness['missing_documents'])}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Agent 2A - Validation and Normalization CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Validate local manifest
    validate_parser = subparsers.add_parser('validate', help='Validate a local manifest')
    validate_parser.add_argument('manifest', help='Path to manifest.json file')
    validate_parser.add_argument('-o', '--output', help='Save results to JSON file')
    validate_parser.add_argument('-v', '--verbose', action='store_true', help='Show detailed output')
    validate_parser.add_argument('--config', help='Configuration file path')
    validate_parser.add_argument('--strict', action='store_true', help='Use strict validation')
    validate_parser.add_argument('--lenient', action='store_true', help='Use lenient validation')
    validate_parser.add_argument('--max-issues', type=int, default=10, help='Maximum issues to display')
    validate_parser.add_argument('--no-events', action='store_true', help='Disable EventBridge events')
    validate_parser.set_defaults(func=validate_local)

    # Validate S3 manifest
    s3_parser = subparsers.add_parser('validate-s3', help='Validate an S3 manifest')
    s3_parser.add_argument('bucket', help='S3 bucket name')
    s3_parser.add_argument('key', help='S3 object key')
    s3_parser.add_argument('-v', '--verbose', action='store_true', help='Show detailed output')
    s3_parser.add_argument('--config', help='Configuration file path')
    s3_parser.add_argument('--output-format', choices=['text', 'json'], default='text',
                           help='Output format (text for human, json for CI/CD)')
    s3_parser.set_defaults(func=validate_s3)

    # Show rules
    rules_parser = subparsers.add_parser('rules', help='Show available validation rules')
    rules_parser.set_defaults(func=show_rules)

    # Show config
    config_parser = subparsers.add_parser('config', help='Show current configuration')
    config_parser.add_argument('--config', help='Configuration file path')
    config_parser.set_defaults(func=show_config)

    # Test loader
    loader_parser = subparsers.add_parser('test-loader', help='Test manifest loading')
    loader_parser.add_argument('manifest', help='Path to manifest.json file')
    loader_parser.add_argument('-v', '--verbose', action='store_true', help='Show detailed output')
    loader_parser.set_defaults(func=test_loader)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    # Execute command
    args.func(args)


if __name__ == "__main__":
    main()