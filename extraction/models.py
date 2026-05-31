from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator


class IcdCode(BaseModel):
    code: str
    description: str
    confidence: float = Field(ge=0, le=1)

    @field_validator("code")
    @classmethod
    def validate_icd_format(cls, v: str) -> str:
        if not re.match(r"^[A-Z][0-9]{2}(\.[0-9A-Z]{1,4})?$", v):
            raise ValueError(f"Invalid ICD-10 format: {v}")
        return v


class Medication(BaseModel):
    name: str
    dosage: str | None = None
    frequency: str | None = None
    route: str | None = "oral"


class Diagnosis(BaseModel):
    text: str
    icd_code: str | None = None
    status: str = Field(pattern=r"^(active|resolved|suspected)$")


class Procedure(BaseModel):
    name: str
    cpt_code: str | None = None
    date: str | None = None


class ClinicalExtraction(BaseModel):
    note_id: str
    patient_id: str | None = None
    visit_date: str | None = None
    icd_codes: list[IcdCode] = []
    medications: list[Medication] = []
    diagnoses: list[Diagnosis] = []
    procedures: list[Procedure] = []
    raw_text_length: int = 0
    extraction_model: str = "claude-sonnet-4-20250514"
    extracted_at: str | None = None


class ExtractionResult(BaseModel):
    successful: list[ClinicalExtraction]
    failed: list[dict]
