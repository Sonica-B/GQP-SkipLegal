# Final Aggregator Lambda

## Overview
Final Aggregator Lambda combines outputs from Agent 3 (RAG validation or comparison), Agent 2A (issues), and Agent 2B (validation) into a single comprehensive JSON report in the output bucket.

**Priority Logic:**
1. First checks for Agent 3 RAG validation (`agent3_rag/rag_validation.json`)
2. If RAG not found, uses Agent 3 comparison (`agent2c/comparison_results.json`)
3. Always includes Agent 2A issues and Agent 2B validation

## Input
- `product_id`: Product/case identifier

## Output Location
`s3://agent1-output/{product_id}/final_validation_report.json`

## Output Structure

### With RAG Validation:
```json
{
  "product_id": "product_123",
  "validation_type": "rag",
  "agent3_rag_validation": {...},
  "rag_status": "pass",
  "agent2a_issues": [...],
  "agent2b_validation": {...},
  "overall_status": {...}
}
```

### With Comparison (fallback):
```json
{
  "product_id": "product_123",
  "validation_type": "comparison",
  "agent3_comparison": {...},
  "comparison_status": "heuristic_resolved",
  "fields_compared": 15,
  "agent2a_issues": [...],
  "agent2b_validation": {...},
  "overall_status": {...}
}
```

## Environment Variables
- `STAGING_BUCKET`: Staging bucket name (default: agent1-staging)
- `OUTPUT_BUCKET`: Output bucket name (default: agent1-output)

## Dependencies
- boto3
- Python 3.11+

## Execution Order
1. Agent 3 RAG validation (first priority) OR Agent 3 comparison (fallback)
2. Agent 2A issues (second priority)
3. Agent 2B validation results (third priority)

## Input Files Checked
- `{product_id}/agent3_rag/rag_validation.json` (priority)
- `{product_id}/agent2c/comparison_results.json` (fallback)
- `{product_id}/agent2a/issues.json`
- `{product_id}/agent2b/validation_results.json`
