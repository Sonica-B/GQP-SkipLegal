# Agent 2A: Deterministic Validation & Normalization

Agent 2A is the second stage in the SkipLegal document processing pipeline. It performs deterministic validation and normalization on Agent 1's extracted manifest data, applying business rules and quality checks to ensure data integrity.

## Overview

Agent 2A takes the manifest JSON output from Agent 1 and:
- Normalizes extracted fields to a canonical schema
- Validates field formats (FEIN, dates, phone numbers, etc.)
- Checks OCR confidence thresholds
- Performs cross-field consistency validation
- Calculates quality scores and gates
- Generates human-readable reports and recommendations

## Architecture

```
Agent 1 Manifest (S3) → Agent 2A → Normalized Output (S3)
                                  ↓
                           EventBridge Event
                                  ↓
                      Agent 2B/3 or Manual Review
```

## Key Features

### 1. **Field Normalization**
- Maps extracted key-values to canonical field names
- Handles synonyms and variations
- Normalizes dates, phone numbers, addresses, etc.
- First-match-wins strategy for duplicates

### 2. **Validation Rules** (15+ built-in)
- **Format Rules**: FEIN, dates, passport numbers, ZIP codes
- **Confidence Rules**: OCR confidence thresholds per field
- **Cross-field Rules**: Date ordering, wage consistency, classification requirements

### 3. **Quality Scoring**
- Weighted scoring system (0-100)
- Configurable severity impacts
- Pass/fail gates with review flags
- Actionable recommendations

### 4. **Output Formats**
- `normalized.json`: Canonical data structure
- `issues.json`: Detailed validation issues
- `metrics.json`: Quality metrics and scores
- `report.html`: Human-readable report (optional)

## Installation

### Prerequisites
- Python 3.11+
- AWS CLI configured
- boto3, pydantic, pyyaml

### Local Setup
```bash
# Clone and navigate to Agent 2A
cd agents/agent2a

# Install dependencies
pip install -r lambdas/requirements.txt

# Install as package (optional)
pip install -e .
```

## Usage

### CLI Commands

```bash
# Validate a local manifest
python -m agent2a.cli validate path/to/manifest.json

# Validate with verbose output
python -m agent2a.cli validate manifest.json -v

# Validate S3 manifest
python -m agent2a.cli validate-s3 my-bucket manifest.json

# Show available rules
python -m agent2a.cli rules

# Show configuration
python -m agent2a.cli config

# Test manifest loader
python -m agent2a.cli test-loader manifest.json
```

### Python API

```python
from agent2a.validator import Agent2AValidator

# Initialize validator
validator = Agent2AValidator()

# Validate S3 manifest
report, output_uris = validator.validate_package(
    bucket="agent1-output",
    key="package123/manifest.json"
)

print(f"Score: {report.score}")
print(f"Pass: {report.pass_gate}")
print(f"Issues: {report.metrics.total_issues}")
```

### Lambda Deployment

```bash
# Deploy to AWS Lambda
cd agents/agent2a/scripts
chmod +x deploy.sh
./deploy.sh

# Or manually
cd agents/agent2a
zip -r agent2a.zip src/ lambdas/
aws lambda update-function-code \
  --function-name skiplegal-agent2a-validator \
  --zip-file fileb://agent2a.zip
```

## Configuration

Configuration via environment variables (prefix: `AGENT2A_`):

```bash
# AWS Configuration
export AGENT2A_AWS_REGION=us-east-2
export AGENT2A_S3_OUTPUT_BUCKET=agent1-output
export AGENT2A_S3_STAGING_BUCKET=agent1-staging

# Validation Thresholds
export AGENT2A_CONF_THRESHOLD_CRITICAL=0.85
export AGENT2A_CONF_THRESHOLD_STANDARD=0.90
export AGENT2A_SCORE_THRESHOLD_PASS=80

# Validation Strictness
export AGENT2A_VALIDATION_STRICTNESS=STANDARD  # LENIENT, STANDARD, STRICT

# Output Options
export AGENT2A_GENERATE_HTML_REPORT=true
export AGENT2A_EMIT_EVENTS=true
```

## Validation Rules

### Critical Rules (Block Processing)
- `FEIN_MISSING`: Federal EIN is required
- `BENEFICIARY_NAME_MISSING`: Beneficiary name required
- `DATE_ORDER_PETITION`: End date before start date
- `WAGE_BELOW_PREVAILING`: Actual wage below prevailing

### Major Rules (Need Review)
- `FEIN_FORMAT_INVALID`: Invalid FEIN format
- `DATE_FORMAT_INVALID`: Invalid date format
- `LOW_CONF_CLUSTER`: Cluster of low-confidence fields
- `EMPLOYER_ADDRESS_INCOMPLETE`: Missing address fields

### Minor Rules (Warnings)
- `PHONE_FORMAT_INVALID`: Invalid phone format
- `EMAIL_FORMAT_INVALID`: Invalid email format
- `CONFIDENCE_LOW`: Field below confidence threshold

## Field Mappings

Field mappings are configured in `src/agent2a/mappings/`:
- `i129_fields.yaml`: I-129 field mappings
- `h1b_fields.yaml`: H1B-specific fields (optional)

Example mapping:
```yaml
employer.fein:
  synonyms:
    - "fein"
    - "ein"
    - "employer identification number"
  regex: "^\\d{2}-?\\d{7}$"
  required: true
  confidence_threshold: 0.85
```

## Output Schema

### Canonical I-129 Structure
```json
{
  "package_id": "pkg_123",
  "employer": {
    "legal_name": "Acme Corp",
    "fein": "12-3456789",
    "address_line1": "123 Main St",
    "city": "San Francisco",
    "state": "CA",
    "zip_code": "94105"
  },
  "beneficiary": {
    "full_name": "John Doe",
    "date_of_birth": "1990-01-15",
    "passport_number": "A12345678"
  },
  "petition": {
    "job_title": "Software Engineer",
    "start_date": "2024-10-01",
    "end_date": "2027-09-30",
    "lca_number": "I-00000-00000"
  }
}
```

### Validation Report
```json
{
  "package_id": "pkg_123",
  "score": 85.5,
  "pass_gate": true,
  "requires_review": false,
  "metrics": {
    "total_issues": 5,
    "critical_count": 0,
    "major_count": 1,
    "minor_count": 4
  },
  "recommendations": [
    "Fix format issues in: employer.phone",
    "Manually verify 2 low-confidence fields"
  ]
}
```

## Testing

```bash
# Run unit tests
cd agents/agent2a
pytest tests/test_agent2a.py -v

# Test with sample manifest
python -m agent2a.cli validate tests/fixtures/sample_manifest.json

# Integration test
python -m agent2a.cli validate-s3 test-bucket test-manifest.json --verbose
```

## Monitoring

### CloudWatch Metrics
- Validation scores distribution
- Pass/fail rates
- Processing times
- Issue counts by severity

### Logging
```python
import logging
logging.basicConfig(level=logging.INFO)

# Logs include:
# - Fields extracted and normalized
# - Rules executed and issues found
# - Score calculation details
# - Output emission status
```

## Troubleshooting

### Common Issues

1. **Low scores on valid documents**
   - Check confidence thresholds
   - Review field mappings
   - Verify OCR quality from Agent 1

2. **Missing critical fields**
   - Ensure Agent 1 extracts required fields
   - Check synonym mappings in YAML
   - Review normalization logic

3. **Lambda timeouts**
   - Increase timeout (default: 300s)
   - Check manifest size
   - Optimize rule execution

### Debug Mode
```bash
export AGENT2A_DEBUG=true
export AGENT2A_LOG_LEVEL=DEBUG
python -m agent2a.cli validate manifest.json -v
```

## Performance

- **Processing Time**: <5 seconds per document
- **Memory Usage**: <512MB typical
- **Cost**: ~$0.10 per 1000 documents (Lambda only)
- **Scalability**: Fully serverless, auto-scales

## Integration

### Upstream (Agent 1)
- Expects manifest.json in S3
- Requires key-values with evidence bundles
- Uses page classifications and grouping

### Downstream (Agent 2B/3)
- Emits normalized.json to S3
- Sends EventBridge event on completion
- Includes pass_gate flag for routing

## Contributing

1. Add new rules in `src/agent2a/rules/`
2. Update field mappings in `mappings/`
3. Add tests in `tests/`
4. Update documentation

## License

Proprietary - SkipLegal

## Support

For issues or questions:
- Check logs in CloudWatch
- Review validation report
- Contact: support@skiplegal.com