from __future__ import annotations

from pydantic import BaseModel

from extraction.models import ClinicalExtraction


class ValidationReport(BaseModel):
    extraction: ClinicalExtraction
    is_valid: bool
    issues: list[str]
    needs_review: bool
    avg_confidence: float


def validate_extraction(
    extraction: ClinicalExtraction,
    min_confidence: float = 0.6,
) -> ValidationReport:
    issues: list[str] = []

    if not extraction.patient_id:
        issues.append("missing patient_id")

    if not extraction.visit_date:
        issues.append("missing visit_date")

    if not extraction.icd_codes and not extraction.diagnoses:
        issues.append("no ICD codes or diagnoses extracted")

    low_conf_codes = [
        c.code for c in extraction.icd_codes if c.confidence < min_confidence
    ]
    if low_conf_codes:
        issues.append(f"low-confidence ICD codes: {', '.join(low_conf_codes)}")

    confidences = [c.confidence for c in extraction.icd_codes]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    needs_review = avg_confidence < min_confidence or len(issues) > 1

    return ValidationReport(
        extraction=extraction,
        is_valid=len(issues) == 0,
        issues=issues,
        needs_review=needs_review,
        avg_confidence=avg_confidence,
    )


def validate_batch(
    extractions: list[ClinicalExtraction],
    min_confidence: float = 0.6,
) -> list[ValidationReport]:
    return [validate_extraction(e, min_confidence) for e in extractions]
