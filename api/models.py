from __future__ import annotations

from pydantic import BaseModel

from extraction.models import ClinicalExtraction


class ExtractRequest(BaseModel):
    text: str
    note_id: str | None = None


class NoteInput(BaseModel):
    text: str
    note_id: str | None = None


class BatchExtractRequest(BaseModel):
    notes: list[NoteInput]


class BatchExtractResponse(BaseModel):
    successful: list[ClinicalExtraction]
    failed: list[dict]
    total: int


class IcdFrequencyRow(BaseModel):
    icd_code: str
    description: str
    icd_chapter: str
    week: str | None
    weekly_note_count: int
    total_notes: int
    total_patients: int
    wow_pct_change: float | None


class MedicationRow(BaseModel):
    medication_name: str
    patient_count: int
    note_count: int
    avg_confidence: float
    most_common_dosage: str | None
    most_common_frequency: str | None


class PatientSummaryRow(BaseModel):
    patient_id: str
    active_condition_count: int
    total_medications: int
    unique_icd_codes: list[str]
    last_visit_date: str | None
    days_since_last_visit: int | None


class QualityRow(BaseModel):
    note_id: str
    source_file: str | None
    note_type: str | None
    total_extractions: int
    avg_confidence: float
    low_confidence_count: int
    needs_review: bool
