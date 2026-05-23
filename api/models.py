from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from extraction.models import ClinicalExtraction


class ExtractRequest(BaseModel):
    text: str
    note_id: Optional[str] = None


class NoteInput(BaseModel):
    text: str
    note_id: Optional[str] = None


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
    week: Optional[str]
    weekly_note_count: int
    total_notes: int
    total_patients: int
    wow_pct_change: Optional[float]


class MedicationRow(BaseModel):
    medication_name: str
    patient_count: int
    note_count: int
    avg_confidence: float
    most_common_dosage: Optional[str]
    most_common_frequency: Optional[str]


class PatientSummaryRow(BaseModel):
    patient_id: str
    active_condition_count: int
    total_medications: int
    unique_icd_codes: list[str]
    last_visit_date: Optional[str]
    days_since_last_visit: Optional[int]


class QualityRow(BaseModel):
    note_id: str
    source_file: Optional[str]
    note_type: Optional[str]
    total_extractions: int
    avg_confidence: float
    low_confidence_count: int
    needs_review: bool
