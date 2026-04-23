import json
import boto3
import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors

s3 = boto3.client("s3")


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Final Aggregator Lambda - Combines outputs and generates JSON + PDF
    """
    try:
        product_id = event.get("product_id")
        if not product_id:
            return {"statusCode": 400, "body": json.dumps({"error": "product_id not found"})}

        staging_bucket = os.environ.get("STAGING_BUCKET", "agent1-staging")
        output_bucket = os.environ.get("OUTPUT_BUCKET", "agent1-output")
        
        print(f"Aggregating results for product_id: {product_id}")

        # Fetch outputs from all agents (Priority: RAG first, then comparison)
        agent3_data = fetch_agent3_rag_output(staging_bucket, product_id)
        if not agent3_data:
            agent3_data = fetch_agent3_comparison_output(staging_bucket, product_id)
        
        agent2a_data = fetch_agent2a_output(staging_bucket, product_id)
        agent2b_data = fetch_agent2b_output(staging_bucket, product_id)

        final_output = build_final_output(product_id, agent3_data, agent2a_data, agent2b_data)

        # Write JSON
        json_key = f"{product_id}/final_validation_report.json"
        s3.put_object(
            Bucket=output_bucket, Key=json_key,
            Body=json.dumps(final_output, indent=2).encode("utf-8"),
            ContentType="application/json"
        )
        print(f"JSON written to s3://{output_bucket}/{json_key}")

        # Generate and upload PDF
        pdf_key = f"{product_id}/final_validation_report.pdf"
        pdf_location = None
        try:
            pdf_buffer = generate_pdf_report(final_output)
            s3.put_object(
                Bucket=output_bucket, Key=pdf_key,
                Body=pdf_buffer.getvalue(),
                ContentType="application/pdf"
            )
            pdf_location = f"s3://{output_bucket}/{pdf_key}"
            print(f"PDF written to {pdf_location}")
        except Exception as pdf_error:
            print(f"PDF generation failed: {str(pdf_error)}")
            import traceback
            traceback.print_exc()
            print("Continuing without PDF...")

        result = {
            "statusCode": 200,
            "product_id": product_id,
            "json_location": f"s3://{output_bucket}/{json_key}",
            "status": "completed"
        }
        if pdf_location:
            result["pdf_location"] = pdf_location
        return result

    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}


def generate_pdf_report(data: Dict[str, Any]) -> BytesIO:
    """Generate comprehensive PDF report matching JSON structure"""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles = getSampleStyleSheet()
    story = []

    # Title
    story.append(Paragraph(f"<b>Validation Report - {data['product_id']}</b>", styles['Title']))
    story.append(Paragraph(f"Generated: {data.get('generated_at', 'N/A')}", styles['Normal']))
    story.append(Spacer(1, 0.2*inch))

    # Overall Status
    status = data.get('overall_status', {})
    story.append(Paragraph("<b>Overall Status</b>", styles['Heading2']))
    status_text = 'PASS' if status.get('pass') else 'FAIL'
    status_data = [
        ['Field', 'Value'],
        ['Status', status_text],
        ['Critical Issues', str(status.get('critical_issues', 0))],
        ['Validation Type', data.get('validation_type', 'N/A')],
        ['Manual Review Required', 'Yes' if status.get('requires_manual_review') else 'No']
    ]
    status_table = Table(status_data, colWidths=[2.5*inch, 3.5*inch])
    status_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('FONTNAME', (1, 1), (1, 1), 'Helvetica-Bold'),  # Make status value bold
        ('TEXTCOLOR', (1, 1), (1, 1), colors.red if status_text == 'FAIL' else colors.green)  # Color code status
    ]))
    story.append(status_table)
    story.append(Spacer(1, 0.3*inch))

    # Agent 3 RAG Validation (if available)
    if data.get('validation_type') == 'rag' and 'agent3_rag_validation' in data:
        story.append(Paragraph("<b>Agent 3 - RAG Validation</b>", styles['Heading2']))
        rag_data = data['agent3_rag_validation']
        story.append(Paragraph(f"Status: {rag_data.get('rag_status', 'N/A')}", styles['Normal']))
        story.append(Paragraph(f"Product ID: {rag_data.get('product_id', 'N/A')}", styles['Normal']))
        story.append(Paragraph(f"Deterministic Status: {rag_data.get('deterministic_status', 'N/A')}", styles['Normal']))
        
        # Show summary statistics
        if 'summary' in rag_data and rag_data['summary']:
            story.append(Paragraph("<b>RAG Summary:</b>", styles['Heading3']))
            summary = rag_data['summary']
            story.append(Paragraph(f"• Total Fields: {summary.get('total_fields_for_rag', 0)}", styles['Normal']))
            story.append(Paragraph(f"• Matches: {summary.get('rag_matches', 0)}", styles['Normal']))
            story.append(Paragraph(f"• Mismatches: {summary.get('rag_mismatches', 0)}", styles['Normal']))
            story.append(Paragraph(f"• Not Found: {summary.get('not_found', 0)}", styles['Normal']))
            story.append(Paragraph(f"• Ambiguous: {summary.get('ambiguous', 0)}", styles['Normal']))
            story.append(Paragraph(f"• Errors: {summary.get('rag_errors', 0)}", styles['Normal']))
            story.append(Spacer(1, 0.2*inch))
        
        # Show field details (mismatches and issues)
        if 'fields' in rag_data and rag_data['fields']:
            story.append(Paragraph("<b>Field Details (Issues):</b>", styles['Heading3']))
            fields = rag_data['fields']
            print(f"DEBUG: Total fields in array: {len(fields)}")
            if len(fields) > 0:
                print(f"DEBUG: First field keys: {list(fields[0].keys())}")
                print(f"DEBUG: First field: {json.dumps(fields[0], indent=2)[:300]}")
            
            issue_count = 0
            for field_item in fields:
                # Check status_after first (rag_mismatch, rag_match, etc), then status_before
                status = field_item.get('status_after') or field_item.get('status_before') or field_item.get('status')
                # Only show fields with issues (mismatches, not found, errors)
                if status and ('mismatch' in status.lower() or 'not_found' in status.lower() or 'error' in status.lower()):
                    issue_count += 1
                    # Show ALL issues (no limit)
                    field_name = field_item.get('field_label') or field_item.get('field_path', 'N/A')
                    story.append(Paragraph(f"<b>{field_name}</b>", styles['Normal']))
                    story.append(Paragraph(f"  Status: {status}", styles['Normal']))
                    if 'i129_value' in field_item:
                        story.append(Paragraph(f"  I-129 Value: {str(field_item.get('i129_value', 'N/A'))[:100]}", styles['Normal']))
                    if 'rag_answer' in field_item:
                        story.append(Paragraph(f"  RAG Answer: {str(field_item.get('rag_answer', 'N/A'))[:100]}", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
            
            print(f"DEBUG: Total issues found: {issue_count}")
            if issue_count == 0:
                story.append(Paragraph("No field-level issues found (all fields matched or were skipped)", styles['Normal']))
            story.append(Spacer(1, 0.2*inch))
        story.append(Spacer(1, 0.3*inch))

    # Agent 3 Comparison (if available)
    if data.get('validation_type') == 'comparison' and 'agent3_comparison' in data:
        story.append(Paragraph("<b>Agent 3 - Field Comparison</b>", styles['Heading2']))
        comp_data = data['agent3_comparison']
        story.append(Paragraph(f"Status: {comp_data.get('status', 'N/A')}", styles['Normal']))
        story.append(Paragraph(f"Fields Compared: {len(comp_data.get('field_comparisons', []))}", styles['Normal']))
        
        if 'field_comparisons' in comp_data:
            story.append(Paragraph("<b>Field Comparisons:</b>", styles['Heading3']))
            for comp in comp_data['field_comparisons']:
                story.append(Paragraph(f"• Field: {comp.get('field_name', 'N/A')}", styles['Normal']))
                story.append(Paragraph(f"  Match: {comp.get('match', 'N/A')}", styles['Normal']))
                story.append(Paragraph(f"  I-129: {comp.get('i129_value', 'N/A')}", styles['Normal']))
                story.append(Paragraph(f"  I-94: {comp.get('i94_value', 'N/A')}", styles['Normal']))
                if not comp.get('match'):
                    story.append(Paragraph(f"  <b>Reason: {comp.get('reason', 'N/A')}</b>", styles['Normal']))
                story.append(Spacer(1, 0.1*inch))
        story.append(Spacer(1, 0.3*inch))

    # Agent 2A Issues (ALL issues)
    story.append(Paragraph(f"<b>Agent 2A - Issues ({data.get('issues_count', 0)})</b>", styles['Heading2']))
    issues = data.get('agent2a_issues', [])
    if issues and isinstance(issues, list):
        for i, issue in enumerate(issues, 1):
            story.append(Paragraph(f"<b>{i}. [{issue.get('severity', 'N/A')}]</b> {issue.get('message', 'N/A')}", styles['Normal']))
            if 'field' in issue:
                story.append(Paragraph(f"   Field: {issue['field']}", styles['Normal']))
            if 'location' in issue:
                story.append(Paragraph(f"   Location: {issue['location']}", styles['Normal']))
            story.append(Spacer(1, 0.1*inch))
    else:
        story.append(Paragraph("No issues found", styles['Normal']))
    story.append(Spacer(1, 0.3*inch))

    # Agent 2B Validation (Complete)
    if 'agent2b_validation' in data and data['agent2b_validation']:
        story.append(Paragraph("<b>Agent 2B - LLM Validation</b>", styles['Heading2']))
        agent2b = data['agent2b_validation']
        
        # Summary
        if 'summary' in agent2b:
            summary = agent2b['summary']
            story.append(Paragraph("<b>Summary:</b>", styles['Heading3']))
            story.append(Paragraph(f"Total Documents: {summary.get('total_documents', 0)}", styles['Normal']))
            story.append(Paragraph(f"Critical: {summary.get('critical', 0)}, Warning: {summary.get('warning', 0)}, Info: {summary.get('info', 0)}", styles['Normal']))
            story.append(Spacer(1, 0.2*inch))
        
        # Documents
        if 'documents' in agent2b:
            story.append(Paragraph("<b>Document Details:</b>", styles['Heading3']))
            for doc_item in agent2b['documents']:
                story.append(Paragraph(f"<b>Document: {doc_item.get('document_name', 'N/A')}</b>", styles['Normal']))
                story.append(Paragraph(f"Status: {doc_item.get('status', 'N/A')}", styles['Normal']))
                
                if 'issues' in doc_item and doc_item['issues']:
                    story.append(Paragraph("Issues:", styles['Normal']))
                    for issue in doc_item['issues']:
                        story.append(Paragraph(f"  • [{issue.get('severity', 'N/A')}] {issue.get('message', 'N/A')}", styles['Normal']))
                        if 'field' in issue:
                            story.append(Paragraph(f"    Field: {issue['field']}", styles['Normal']))
                story.append(Spacer(1, 0.15*inch))
        story.append(Spacer(1, 0.3*inch))

    # Metadata
    story.append(Paragraph("<b>Report Metadata</b>", styles['Heading2']))
    story.append(Paragraph(f"Product ID: {data.get('product_id', 'N/A')}", styles['Normal']))
    story.append(Paragraph(f"Case ID: {data.get('case_id', 'N/A')}", styles['Normal']))
    story.append(Paragraph(f"Pipeline Version: {data.get('pipeline_version', 'N/A')}", styles['Normal']))
    story.append(Paragraph(f"Status: {data.get('status', 'N/A')}", styles['Normal']))

    doc.build(story)
    buffer.seek(0)
    return buffer


def fetch_agent3_rag_output(bucket: str, product_id: str) -> Optional[Dict]:
    try:
        key = f"{product_id}/agent3_rag/rag_validation.json"
        response = s3.get_object(Bucket=bucket, Key=key)
        data = json.loads(response["Body"].read().decode("utf-8"))
        print(f"✓ Fetched Agent 3 RAG validation from {key}")
        print(f"DEBUG: Agent 3 RAG data keys: {list(data.keys())}")
        print(f"DEBUG: validation_results exists: {'validation_results' in data}")
        if 'validation_results' in data:
            print(f"DEBUG: validation_results content: {json.dumps(data['validation_results'], indent=2)[:500]}")
        return data
    except Exception as e:
        print(f"Agent 3 RAG not found: {str(e)}")
        return None


def fetch_agent3_comparison_output(bucket: str, product_id: str) -> Optional[Dict]:
    try:
        key = f"{product_id}/agent2c/comparison_results.json"
        response = s3.get_object(Bucket=bucket, Key=key)
        data = json.loads(response["Body"].read().decode("utf-8"))
        print(f"✓ Fetched Agent 3 comparison data from {key}")
        return data
    except Exception as e:
        print(f"Agent 3 comparison not found: {str(e)}")
        return None


def fetch_agent2a_output(bucket: str, product_id: str) -> Optional[Dict]:
    try:
        key = f"{product_id}/agent2a/issues.json"
        response = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(response["Body"].read().decode("utf-8"))
    except Exception as e:
        print(f"Agent 2A not found: {str(e)}")
        return None


def fetch_agent2b_output(bucket: str, product_id: str) -> Optional[Dict]:
    try:
        key = f"{product_id}/agent2b/validation_results.json"
        response = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(response["Body"].read().decode("utf-8"))
    except Exception as e:
        print(f"Agent 2B not found: {str(e)}")
        return None


def build_final_output(product_id: str, agent3_data: Optional[Dict], agent2a_data: Optional[Dict], agent2b_data: Optional[Dict]) -> Dict[str, Any]:
    final_output = {
        "product_id": product_id,
        "case_id": product_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pipeline_version": "1.0",
        "status": "completed",
    }

    if agent3_data:
        if "rag_status" in agent3_data:
            final_output["agent3_rag_validation"] = agent3_data
            final_output["validation_type"] = "rag"
            final_output["rag_status"] = agent3_data.get("rag_status", "unknown")
        else:
            final_output["agent3_comparison"] = agent3_data
            final_output["validation_type"] = "comparison"
            final_output["comparison_status"] = agent3_data.get("status", "unknown")
            final_output["fields_compared"] = len(agent3_data.get("field_comparisons", []))
    else:
        final_output["validation_type"] = "not_available"

    final_output["agent2a_issues"] = agent2a_data if agent2a_data else []
    final_output["issues_count"] = len(agent2a_data) if isinstance(agent2a_data, list) else 0

    if agent2b_data:
        final_output["agent2b_validation"] = agent2b_data
        if "summary" in agent2b_data:
            final_output["validation_summary"] = agent2b_data["summary"]
    else:
        final_output["agent2b_validation"] = {}
        final_output["validation_summary"] = {}

    critical_issues = 0
    if agent2a_data and isinstance(agent2a_data, list):
        critical_issues += sum(1 for issue in agent2a_data if issue.get("severity") == "CRITICAL")
    if agent2b_data and "summary" in agent2b_data:
        critical_issues += agent2b_data["summary"].get("critical", 0)
    
    # Count Agent 3 mismatches as critical issues
    if agent3_data:
        if "rag_status" in agent3_data and "summary" in agent3_data:
            critical_issues += agent3_data["summary"].get("rag_mismatches", 0)
        elif "field_comparisons" in agent3_data:
            critical_issues += sum(1 for comp in agent3_data["field_comparisons"] if not comp.get("match", True))

    validation_failed = False
    if agent3_data:
        if "rag_status" in agent3_data:
            validation_failed = agent3_data.get("rag_status") != "pass"
        else:
            validation_failed = agent3_data.get("status") == "fallback_to_rag"

    final_output["overall_status"] = {
        "pass": critical_issues == 0 and not validation_failed,
        "critical_issues": critical_issues,
        "validation_type": final_output.get("validation_type", "not_available"),
        "requires_manual_review": critical_issues > 0 or validation_failed,
    }

    return final_output
