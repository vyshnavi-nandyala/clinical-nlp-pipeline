# Architecture — Clinical NLP Pipeline

## Data Flow

```
S3 (raw/notes/)
     │
     ▼ AWS Textract (PDFs → text)
     │
     ▼ Claude API (NLP extraction → JSON)
     │
     ▼ Snowflake RAW schema
         ├── CLINICAL_NOTES
         ├── ICD_EXTRACTIONS
         ├── MEDICATION_EXTRACTIONS
         ├── DIAGNOSIS_EXTRACTIONS
         └── PROCEDURE_EXTRACTIONS
     │
     ▼ dbt (RAW → SILVER → GOLD)
         ├── Staging views (SILVER)
         ├── Intermediate tables (SILVER)
         └── Mart tables (GOLD)
     │
     ▼ FastAPI + Streamlit (read from GOLD)
```

Clinical notes (synthetic .txt + .pdf) are uploaded to S3. The daily Airflow DAG
scans for unprocessed keys, runs Textract on PDFs to extract text, batches them
through Claude for entity extraction, and bulk-loads to Snowflake RAW. dbt then
transforms RAW → SILVER (staging + intermediate) → GOLD (mart tables). The FastAPI
serves the GOLD marts to the Streamlit dashboard and external consumers.

---

## Gold Mart Data Dictionary

### `GOLD.MART_ICD_FREQUENCY`

| Column | Type | Description |
|---|---|---|
| `icd_code` | VARCHAR(10) | ICD-10 code (e.g. E11.9) |
| `description` | VARCHAR(500) | Human-readable ICD description |
| `icd_chapter` | VARCHAR(1) | First letter of ICD code — maps to disease chapter |
| `week` | DATE | ISO week start date (Monday) |
| `weekly_note_count` | INTEGER | Distinct notes containing this code in the week |
| `weekly_patient_count` | INTEGER | Distinct patients with this code in the week |
| `total_notes` | INTEGER | All-time distinct notes with this code |
| `total_patients` | INTEGER | All-time distinct patients with this code |
| `wow_pct_change` | FLOAT | Week-over-week % change in weekly_note_count; NULL for first week |

### `GOLD.MART_MEDICATION_PREVALENCE`

| Column | Type | Description |
|---|---|---|
| `medication_name` | VARCHAR(200) | Normalized medication name as extracted |
| `patient_count` | INTEGER | Distinct patients prescribed this medication |
| `note_count` | INTEGER | Distinct notes mentioning this medication |
| `avg_confidence` | FLOAT | Average ICD confidence for notes also containing this medication |
| `most_common_dosage` | VARCHAR(100) | Mode dosage (highest frequency dosage string) |
| `most_common_frequency` | VARCHAR(100) | Mode administration frequency |

### `GOLD.MART_PATIENT_CONDITION_SUMMARY`

| Column | Type | Description |
|---|---|---|
| `patient_id` | VARCHAR(36) | UUID patient identifier |
| `active_condition_count` | INTEGER | Count of distinct active ICD codes from int_patient_conditions |
| `total_medications` | INTEGER | Count of distinct medication names from int_medication_timeline |
| `unique_icd_codes` | ARRAY | Array of distinct ICD codes associated with this patient |
| `last_visit_date` | DATE | Most recent visit_date across all notes for this patient |
| `days_since_last_visit` | INTEGER | Calendar days between last_visit_date and today |

### `GOLD.MART_EXTRACTION_QUALITY`

| Column | Type | Description |
|---|---|---|
| `note_id` | VARCHAR(36) | Note identifier |
| `source_file` | VARCHAR(500) | Original S3 key or file path |
| `note_type` | VARCHAR(50) | soap, discharge, or prescription |
| `total_extractions` | INTEGER | Sum of ICD + medication + diagnosis extractions for this note |
| `avg_confidence` | FLOAT | Average ICD confidence score (0–1) |
| `low_confidence_count` | INTEGER | Count of ICD extractions with confidence < 0.7 |
| `completeness_score` | FLOAT | Weighted completeness: (icd*0.4 + med*0.3 + diag*0.3) / 5, capped at 1.0 |
| `has_patient_id` | BOOLEAN | Whether patient_id was present in the source note |
| `needs_review` | BOOLEAN | TRUE when avg_confidence < 0.6 |

---

## Claude Prompt Design Rationale

### Why XML wrapper tags?
Claude reliably outputs structured data when asked to wrap it in a named XML tag.
Using `<extraction>…</extraction>` as the envelope makes regex extraction
unambiguous — the boundary is always the tag pair, never a fenced code block that
might vary. This avoids brittle heuristics like stripping ` ```json ` markers.

### Why JSON schema in the system prompt?
The system prompt contains an *example* JSON object that matches the Pydantic model
schema exactly. This exploits Claude's instruction-following and few-shot capabilities:
the example acts as a schema constraint without requiring a separate JSON Schema spec.
Confidence scores, null fields, and the ICD-10 regex pattern are all stated in plain
English rules that follow the example, which improves adherence.

### Retry strategy
On JSON parse failure or Pydantic validation error, the assistant turn is preserved in
the conversation history and a new user message is appended:
`"Fix the JSON: <error message>"`. This gives Claude full context of what it produced
and what went wrong. Maximum 2 retries per note. Notes that fail all retries are
collected in a dead-letter list (`failed_extractions`) for manual review.

---

## HIPAA Compatibility Note

All data in this pipeline is **100% synthetic**. No real patient data is used at any
point. The architecture is designed to be HIPAA-compatible:

- **S3**: Server-side encryption at rest (SSE-S3 or SSE-KMS). TLS in transit.
- **Snowflake**: Row-level security via RBAC (`SYSADMIN` role scoped to this database).
  Column-level masking policies can be applied to NOTE_TEXT if real data is onboarded.
- **No PHI in logs**: Airflow logs capture counts and file names only; note text is
  never logged.
- **Audit trail**: `LOADED_AT` and `EXTRACTED_AT` timestamps on every row enable
  complete lineage auditing.

---

## Extraction Quality Metrics

The eval harness (`tests/eval/run_eval.py`) computes ICD F1 on 20 hand-labelled gold
notes. **F1 ≥ 0.80** means:

- At 0.80 F1 with balanced precision/recall ≈ 0.80 each: for every 10 expected ICD
  codes, the model correctly identifies at least 8 and introduces at most 2 spurious
  codes.
- In practice this means missed codes (false negatives) are acceptable for implicit
  or incidental mentions; only explicit ICD codes or unambiguous diagnoses are extracted.
- This threshold is conservative for a production clinical system where downstream
  coding staff review flagged extractions (avg_confidence < 0.6).
