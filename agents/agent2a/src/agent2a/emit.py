"""
Output emission module for Agent 2A.

This module handles writing validation results to S3 and
emitting EventBridge events for downstream processing.
"""

import json
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

from agent2a.models import (
    CanonicalI129, ValidationReport, ValidationIssue,
    EvidenceRef
)
from agent2a.config import Agent2AConfig

logger = logging.getLogger(__name__)


class OutputEmitter:
    """
    Handles output emission to S3 and EventBridge.

    This class manages writing all Agent 2A outputs including
    normalized data, validation reports, and metrics to S3,
    and emits events for orchestration.
    """

    def __init__(self, config: Agent2AConfig):
        """
        Initialize the OutputEmitter.

        Args:
            config: Agent 2A configuration
        """
        self.config = config
        self.s3_client = boto3.client('s3', region_name=config.AWS_REGION)
        self.events_client = boto3.client('events', region_name=config.AWS_REGION)

    def emit_all(
        self,
        package_id: str,
        canonical: CanonicalI129,
        report: ValidationReport,
        evidence_map: Dict[str, EvidenceRef],
        processing_time: float
    ) -> Dict[str, str]:
        """
        Emit all outputs for a validation run.

        Args:
            package_id: Unique package identifier
            canonical: Normalized canonical data
            report: Validation report with issues and metrics
            evidence_map: Evidence references for fields
            processing_time: Processing duration in seconds

        Returns:
            Dictionary of S3 URIs for emitted files
        """
        output_uris = {}

        try:
            # Prepare base path
            base_path = f"{package_id}/{self.config.OUTPUT_PREFIX}"

            # Emit normalized data
            if "json" in self.config.OUTPUT_FORMATS:
                normalized_uri = self._emit_normalized_json(base_path, canonical, evidence_map)
                output_uris["normalized"] = normalized_uri

            # Emit validation issues
            issues_uri = self._emit_issues(base_path, report.issues)
            output_uris["issues"] = issues_uri

            # Emit metrics
            metrics_uri = self._emit_metrics(base_path, report)
            output_uris["metrics"] = metrics_uri

            # Emit HTML report if enabled
            if self.config.GENERATE_HTML_REPORT:
                html_uri = self._emit_html_report(base_path, canonical, report)
                output_uris["report_html"] = html_uri

            # Emit Parquet if enabled
            if self.config.GENERATE_PARQUET:
                parquet_uri = self._emit_parquet(base_path, canonical)
                output_uris["normalized_parquet"] = parquet_uri

            # Emit combined summary
            summary_uri = self._emit_summary(base_path, canonical, report, output_uris)
            output_uris["summary"] = summary_uri

            # Emit EventBridge event
            if self.config.EMIT_EVENTS:
                self._emit_event(package_id, report, output_uris)

            logger.info(f"Successfully emitted all outputs for {package_id}")
            return output_uris

        except Exception as e:
            logger.error(f"Failed to emit outputs for {package_id}: {e}")
            raise

    def _emit_normalized_json(
        self,
        base_path: str,
        canonical: CanonicalI129,
        evidence_map: Dict[str, EvidenceRef]
    ) -> str:
        """Emit normalized data as JSON."""
        # Prepare normalized data with evidence
        normalized_data = canonical.model_dump(mode='json')

        # Add evidence information
        evidence_data = {}
        for field_path, evidence in evidence_map.items():
            if evidence:
                evidence_data[field_path] = {
                    "page_id": evidence.page_id,
                    "confidence": evidence.confidence,
                    "s3_uri": evidence.s3_uri,
                    "bbox": evidence.bbox.model_dump() if evidence.bbox else None
                }

        normalized_data["_evidence"] = evidence_data

        # Write to S3
        key = f"{base_path}/normalized.json"
        return self._write_json_to_s3(key, normalized_data)

    def _emit_issues(self, base_path: str, issues: List[ValidationIssue]) -> str:
        """Emit validation issues as JSON."""
        issues_data = []

        for issue in issues:
            issue_dict = issue.model_dump(mode='json')
            # Ensure evidence is serializable
            if issue_dict.get("evidence"):
                evidence = issue_dict["evidence"]
                if evidence.get("bbox") and hasattr(evidence["bbox"], "model_dump"):
                    evidence["bbox"] = evidence["bbox"].model_dump()
            issues_data.append(issue_dict)

        key = f"{base_path}/issues.json"
        return self._write_json_to_s3(key, issues_data)

    def _emit_metrics(self, base_path: str, report: ValidationReport) -> str:
        """Emit validation metrics as JSON."""
        metrics_data = {
            "package_id": report.package_id,
            "timestamp": report.timestamp.isoformat(),
            "score": report.score,
            "pass_gate": report.pass_gate,
            "requires_review": report.requires_review,
            "metrics": report.metrics.model_dump(),
            "processing_time_seconds": report.processing_time_seconds,
            "agent_version": report.agent_version,
            "rules_version": report.rules_version,
            "issue_summary": {
                "total": report.metrics.total_issues,
                "by_severity": {
                    "critical": report.metrics.critical_count,
                    "major": report.metrics.major_count,
                    "minor": report.metrics.minor_count,
                    "info": report.metrics.info_count
                },
                "by_type": {
                    "format": report.metrics.format_issues,
                    "confidence": report.metrics.confidence_issues,
                    "crossfield": report.metrics.crossfield_issues,
                    "required": report.metrics.required_issues
                }
            },
            "recommendations": report.recommendations
        }

        key = f"{base_path}/metrics.json"
        return self._write_json_to_s3(key, metrics_data)

    def _emit_html_report(
        self,
        base_path: str,
        canonical: CanonicalI129,
        report: ValidationReport
    ) -> str:
        """Generate and emit HTML report."""
        html_content = self._generate_html_report(canonical, report)
        key = f"{base_path}/report.html"

        try:
            self.s3_client.put_object(
                Bucket=self.config.S3_OUTPUT_BUCKET,
                Key=key,
                Body=html_content.encode('utf-8'),
                ContentType='text/html'
            )
            uri = f"s3://{self.config.S3_OUTPUT_BUCKET}/{key}"
            logger.info(f"Emitted HTML report to {uri}")
            return uri

        except ClientError as e:
            logger.error(f"Failed to emit HTML report: {e}")
            raise

    def _generate_html_report(self, canonical: CanonicalI129, report: ValidationReport) -> str:
        """Generate HTML report content."""
        # Simple HTML template (would be more sophisticated in production)
        severity_colors = {
            "CRITICAL": "#dc3545",
            "MAJOR": "#fd7e14",
            "MINOR": "#ffc107",
            "INFO": "#17a2b8"
        }

        issues_html = ""
        for issue in report.issues:
            color = severity_colors.get(issue.severity, "#6c757d")
            issues_html += f"""
            <div class="issue" style="border-left: 4px solid {color}; padding: 10px; margin: 10px 0;">
                <div class="severity" style="color: {color}; font-weight: bold;">{issue.severity}</div>
                <div class="message">{issue.message}</div>
                <div class="details" style="font-size: 0.9em; color: #666;">
                    Field: {issue.field or 'N/A'} | Rule: {issue.rule}
                    {f'| Suggestion: {issue.suggestion}' if issue.suggestion else ''}
                </div>
            </div>
            """

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Agent 2A Validation Report - {canonical.package_id}</title>
            <style>
                body {{ font-family: Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; }}
                h1 {{ color: #333; }}
                .header {{ background: #f8f9fa; padding: 20px; border-radius: 5px; margin-bottom: 20px; }}
                .score {{ font-size: 2em; font-weight: bold; color: {'#28a745' if report.pass_gate else '#dc3545'}; }}
                .metrics {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }}
                .metric {{ background: #f8f9fa; padding: 15px; border-radius: 5px; }}
                .metric-label {{ color: #666; font-size: 0.9em; }}
                .metric-value {{ font-size: 1.5em; font-weight: bold; }}
                .recommendations {{ background: #e7f3ff; padding: 15px; border-radius: 5px; margin: 20px 0; }}
                .issues-container {{ margin: 20px 0; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Agent 2A Validation Report</h1>
                <div>Package ID: {canonical.package_id}</div>
                <div>Generated: {report.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}</div>
                <div>Classification: {canonical.classification}</div>
            </div>

            <div class="metrics">
                <div class="metric">
                    <div class="metric-label">Quality Score</div>
                    <div class="metric-value score">{report.score:.1f}%</div>
                </div>
                <div class="metric">
                    <div class="metric-label">Status</div>
                    <div class="metric-value">{'PASS' if report.pass_gate else 'FAIL'}</div>
                </div>
                <div class="metric">
                    <div class="metric-label">Total Issues</div>
                    <div class="metric-value">{report.metrics.total_issues}</div>
                </div>
                <div class="metric">
                    <div class="metric-label">Critical Issues</div>
                    <div class="metric-value" style="color: #dc3545;">{report.metrics.critical_count}</div>
                </div>
                <div class="metric">
                    <div class="metric-label">Field Coverage</div>
                    <div class="metric-value">{report.metrics.field_coverage_percent:.0f}%</div>
                </div>
                <div class="metric">
                    <div class="metric-label">Avg Confidence</div>
                    <div class="metric-value">{report.metrics.avg_confidence:.2f}</div>
                </div>
            </div>

            <div class="recommendations">
                <h2>Recommendations</h2>
                <ul>
                    {''.join(f'<li>{rec}</li>' for rec in report.recommendations)}
                </ul>
            </div>

            <div class="issues-container">
                <h2>Validation Issues ({len(report.issues)})</h2>
                {issues_html}
            </div>

            <div class="footer" style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; color: #666;">
                <div>Agent Version: {report.agent_version} | Rules Version: {report.rules_version}</div>
                <div>Processing Time: {report.processing_time_seconds:.2f}s</div>
            </div>
        </body>
        </html>
        """

        return html

    def _emit_parquet(self, base_path: str, canonical: CanonicalI129) -> str:
        """Emit normalized data as Parquet (requires pandas/pyarrow)."""
        # This would require pandas and pyarrow dependencies
        # For now, we'll skip the actual implementation
        logger.warning("Parquet output is not implemented in this version")
        return ""

    def _emit_summary(
        self,
        base_path: str,
        canonical: CanonicalI129,
        report: ValidationReport,
        output_uris: Dict[str, str]
    ) -> str:
        """Emit a summary file with all output references."""
        summary_data = {
            "package_id": canonical.package_id,
            "processing_timestamp": datetime.utcnow().isoformat(),
            "agent_version": report.agent_version,
            "validation_result": {
                "score": report.score,
                "pass_gate": report.pass_gate,
                "requires_review": report.requires_review,
                "total_issues": report.metrics.total_issues,
                "critical_issues": report.metrics.critical_count
            },
            "canonical_summary": {
                "classification": canonical.classification,
                "employer_name": canonical.employer.legal_name,
                "beneficiary_name": canonical.beneficiary.full_name,
                "job_title": canonical.petition.job_title,
                "start_date": canonical.petition.start_date,
                "end_date": canonical.petition.end_date,
                "fields_normalized": canonical.normalized_fields
            },
            "outputs": output_uris,
            "next_agent": "agent2b" if report.pass_gate else "manual_review"
        }

        key = f"{base_path}/summary.json"
        return self._write_json_to_s3(key, summary_data)

    def _write_json_to_s3(self, key: str, data: Any) -> str:
        """Write JSON data to S3."""
        try:
            json_content = json.dumps(data, indent=2, default=str)

            self.s3_client.put_object(
                Bucket=self.config.S3_OUTPUT_BUCKET,
                Key=key,
                Body=json_content.encode('utf-8'),
                ContentType='application/json'
            )

            uri = f"s3://{self.config.S3_OUTPUT_BUCKET}/{key}"
            logger.debug(f"Written JSON to {uri}")
            return uri

        except ClientError as e:
            logger.error(f"Failed to write JSON to S3: {e}")
            raise

    def _emit_event(
        self,
        package_id: str,
        report: ValidationReport,
        output_uris: Dict[str, str]
    ):
        """Emit EventBridge event for orchestration."""
        try:
            event_detail = {
                "package_id": package_id,
                "agent": "agent2a",
                "timestamp": datetime.utcnow().isoformat(),
                "validation_result": {
                    "score": report.score,
                    "pass_gate": report.pass_gate,
                    "requires_review": report.requires_review,
                    "critical_issues": report.metrics.critical_count,
                    "total_issues": report.metrics.total_issues
                },
                "outputs": output_uris,
                "next_agent": "agent2b" if report.pass_gate else "manual_review"
            }

            response = self.events_client.put_events(
                Entries=[
                    {
                        "Source": "skiplegal.agent2a",
                        "DetailType": "agent2a.validation.completed",
                        "Detail": json.dumps(event_detail),
                        "EventBusName": self.config.EVENTBUS_NAME
                    }
                ]
            )

            if response["FailedEntryCount"] > 0:
                logger.error(f"Failed to emit event: {response['Entries']}")
            else:
                logger.info(f"Emitted EventBridge event for {package_id}")

        except ClientError as e:
            logger.error(f"Failed to emit EventBridge event: {e}")
            # Don't raise - event emission failure shouldn't block processing


class QuarantineManager:
    """Manages quarantine for failed validations."""

    def __init__(self, config: Agent2AConfig):
        """Initialize quarantine manager."""
        self.config = config
        self.s3_client = boto3.client('s3', region_name=config.AWS_REGION)

    def quarantine_package(
        self,
        package_id: str,
        reason: str,
        metadata: Dict[str, Any]
    ) -> str:
        """
        Move package to quarantine bucket.

        Args:
            package_id: Package identifier
            reason: Quarantine reason
            metadata: Additional metadata

        Returns:
            S3 URI of quarantine location
        """
        if not self.config.QUARANTINE_ON_ERROR:
            logger.info("Quarantine is disabled")
            return ""

        try:
            quarantine_data = {
                "package_id": package_id,
                "quarantine_timestamp": datetime.utcnow().isoformat(),
                "reason": reason,
                "metadata": metadata
            }

            key = f"{package_id}/quarantine_info.json"
            json_content = json.dumps(quarantine_data, indent=2, default=str)

            self.s3_client.put_object(
                Bucket=self.config.S3_QUARANTINE_BUCKET,
                Key=key,
                Body=json_content.encode('utf-8'),
                ContentType='application/json'
            )

            uri = f"s3://{self.config.S3_QUARANTINE_BUCKET}/{key}"
            logger.warning(f"Package {package_id} quarantined: {reason}")
            return uri

        except ClientError as e:
            logger.error(f"Failed to quarantine package: {e}")
            return ""