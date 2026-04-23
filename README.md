# SkipLegal – Agent-1

## Overview
Agent1 is a document processing pipeline that uses AWS services to analyze and extract information from various document types including academic transcripts, licenses, and immigration documents.

## Team
- **Mansi** — AWS Infrastructure & Orchestration
- **Nandini** — Data Models, Manifest & DB Indexing
- **Shreya** — CV / Grouping / API Schema
- **Pradyumn** — ML Classifier & Tests

## Quick Start

### Prerequisites
```bash
# Install Python 3.11+
python --version

# Install dependencies
pip install -e .
pip install boto3 pdf2image reportlab opencv-python-headless

# Install poppler (for PDF processing)
# Ubuntu: sudo apt-get install poppler-utils
# macOS: brew install poppler
# Windows: Download from GitHub releases
```

### Run Tests
```bash
# Test with sample documents
python run_tests.py

# Test with specific file
python run_tests.py --pdf agents/agent1/samples/I94.pdf
```

## AWS Setup

### Configure Permissions
```bash
# Setup S3 and IAM policies
python agents/agent1/scripts/setup_s3_policies.py

# Configure Lambda triggers
python agents/agent1/scripts/configure_s3_triggers.py
```

### Upload Documents
```bash
# Upload samples to S3 for processing
python agents/agent1/scripts/upload_samples_to_s3.py --monitor
```

## Pipeline Architecture
- **S3 Buckets**: agent1-incoming, staging, output, quarantine
- **Step Functions**: Agent1Pipeline with 11 processing states
- **Lambda**: BucketNotificationsHandler for S3 triggers
- **Textract**: OCR and document analysis

## Branching Strategy

![Branching_Strategy](Branching_Strategy.jpg "Branching Strategy")

- **main** (protected) → **integration** → **agent1/base** → **feature/**
- PR flow: `feature → agent1/base → integration → main`
- Hotfixes: `main → hotfix → main → down-merge`

## Development

### Windows Setup
```powershell
# Allow scripts
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# Setup environment
scripts\win\dev-setup.ps1

# Activate
scripts\win\activate.ps1
```

### Linux/Mac Setup
```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e .
```

## Documentation
- API Reference: `agents/agent1/docs/API.md`
- AWS Integration: `agents/agent1/docs/AWS_INTEGRATION_GUIDE.md`
- Deployment: `agents/agent1/docs/DEPLOYMENT_GUIDE.md`
