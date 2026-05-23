from __future__ import annotations

import re
from typing import Optional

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
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    route: Optional[str] = "oral"


class Diagnosis(BaseModel):
    text: str
    icd_code: Optional[str] = None
    status: str = Field(pattern=r"^(active|resolved|suspected)$")


class Procedure(BaseModel):
    name: str
    cpt_code: Optional[str] = None
    date: Optional[str] = None


class ClinicalExtraction(BaseModel):
    note_id: str
    patient_id: Optional[str] = None
    visit_date: Optional[str] = None
    icd_codes: list[IcdCode] = []
    medications: list[Medication] = []
    diagnoses: list[Diagnosis] = []
    procedures: list[Procedure] = []
    raw_text_length: int = 0
    extraction_model: str = "claude-sonnet-4-20250514"
    extracted_at: Optional[str] = None


class ExtractionResult(BaseModel):
    successful: list[ClinicalExtraction]
    failed: list[dict]
