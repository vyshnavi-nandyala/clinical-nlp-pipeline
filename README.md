# Clinical Notes NLP Pipeline — AI-powered ICD & medication extraction

![Python 3.11](https://img.shields.io/badge/Python-3.11-blue)
![Snowflake](https://img.shields.io/badge/Snowflake-Data_Warehouse-29B5E8)
![dbt](https://img.shields.io/badge/dbt-1.8-FF694B)
![Claude API](https://img.shields.io/badge/Claude-Sonnet-6B48FF)
![Apache Airflow](https://img.shields.io/badge/Apache_Airflow-2.10-017CEE)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B)

## What it does

An end-to-end AI pipeline that ingests synthetic clinical notes (SOAP, discharge summaries, prescriptions) from S3, extracts ICD-10 codes, medications, diagnoses, and procedures using Claude claude-sonnet-4-20250514, loads structured results to Snowflake, and surfaces analytics through a Streamlit dashboard backed by dbt-transformed gold marts.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full data flow, prompt design rationale, and HIPAA compatibility notes.

## Quickstart

```bash
git clone <repo-url>
cd clinical-nlp-pipeline

pip install -r requirements.txt

cp .env.example .env
# Fill in ANTHROPIC_API_KEY, AWS_*, SNOWFLAKE_* in .env

# Bootstrap Snowflake schema (run once)
snowsql -f extraction/snowflake_setup.sql

# Generate 500 synthetic notes
make generate

# Upload to S3
make upload

# Extract entities and load to Snowflake
make extract

# Build dbt models
make dbt-build

# Start the API (in one terminal)
make api

# Start the dashboard (in another terminal)
make streamlit
```

## Example extraction JSON

```json
{
  "note_id": "note_abc123_0042",
  "patient_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "visit_date": "2024-03-15",
  "icd_codes": [
    {
      "code": "E11.9",
      "description": "Type 2 diabetes mellitus without complications",
      "confidence": 0.97
    },
    {
      "code": "I10",
      "description": "Essential (primary) hypertension",
      "confidence": 0.91
    }
  ],
  "medications": [
    {
      "name": "Metformin",
      "dosage": "1000mg",
      "frequency": "twice daily",
      "route": "oral"
    },
    {
      "name": "Lisinopril",
      "dosage": "10mg",
      "frequency": "once daily",
      "route": "oral"
    }
  ],
  "diagnoses": [
    {
      "text": "Type 2 diabetes mellitus",
      "icd_code": "E11.9",
      "status": "active"
    }
  ],
  "procedures": [
    {
      "name": "Hemoglobin A1c measurement",
      "cpt_code": "83036",
      "date": "2024-03-15"
    }
  ],
  "raw_text_length": 1024,
  "extraction_model": "claude-sonnet-4-20250514",
  "extracted_at": "2024-03-15T14:32:07Z"
}
```

## Dashboard

![Dashboard placeholder](https://via.placeholder.com/800x400?text=Streamlit+Dashboard)

*Screenshot after running `make streamlit`*

## Stack

| Layer | Technology |
|---|---|
| Note generation | Faker + ReportLab |
| Storage | AWS S3 |
| OCR | AWS Textract |
| NLP extraction | Anthropic Claude claude-sonnet-4-20250514 |
| Data warehouse | Snowflake |
| Transformation | dbt-snowflake |
| Orchestration | Apache Airflow 2.10 |
| API | FastAPI + uvicorn |
| Dashboard | Streamlit + Plotly |
| Testing | pytest + pytest-asyncio |

## Contributing

1. Fork the repo and create a feature branch.
2. Run `make test` to ensure all tests pass.
3. Run `ruff check .` and `mypy extraction/ api/` before opening a PR.
4. All data must remain synthetic — never commit real patient data.
