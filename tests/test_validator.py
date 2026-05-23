"""Tests for Pydantic models and validator business logic."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from extraction.models import ClinicalExtraction, Diagnosis, IcdCode, Medication
from extraction.validator import validate_extraction


class TestIcdCodeModel:
    def test_valid_icd_code_no_decimal(self) -> None:
        code = IcdCode(code="I10", description="Essential hypertension", confidence=0.9)
        assert code.code == "I10"

    def test_valid_icd_code_with_decimal(self) -> None:
        code = IcdCode(code="E11.9", description="Type 2 diabetes", confidence=0.85)
        assert code.code == "E11.9"

    def test_valid_icd_code_long_suffix(self) -> None:
        code = IcdCode(code="M17.11", description="Osteoarthritis knee", confidence=0.75)
        assert code.code == "M17.11"

    def test_rejects_all_numeric_code(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            IcdCode(code="12345", description="test", confidence=0.9)
        assert "Invalid ICD-10 format" in str(exc_info.value)

    def test_rejects_lowercase_code(self) -> None:
        with pytest.raises(ValidationError):
            IcdCode(code="e11.9", description="test", confidence=0.9)

    def test_rejects_too_short_code(self) -> None:
        with pytest.raises(ValidationError):
            IcdCode(code="A1", description="test", confidence=0.9)

    def test_confidence_upper_bound(self) -> None:
        with pytest.raises(ValidationError):
            IcdCode(code="I10", description="test", confidence=1.5)

    def test_confidence_lower_bound(self) -> None:
        with pytest.raises(ValidationError):
            IcdCode(code="I10", description="test", confidence=-0.1)

    def test_confidence_boundary_zero(self) -> None:
        code = IcdCode(code="I10", description="test", confidence=0.0)
        assert code.confidence == 0.0

    def test_confidence_boundary_one(self) -> None:
        code = IcdCode(code="I10", description="test", confidence=1.0)
        assert code.confidence == 1.0


class TestDiagnosisModel:
    def test_valid_active_status(self) -> None:
        d = Diagnosis(text="Hypertension", status="active")
        assert d.status == "active"

    def test_valid_resolved_status(self) -> None:
        d = Diagnosis(text="Hypertension", status="resolved")
        assert d.status == "resolved"

    def test_valid_suspected_status(self) -> None:
        d = Diagnosis(text="Hypertension", status="suspected")
        assert d.status == "suspected"

    def test_rejects_invalid_status(self) -> None:
        with pytest.raises(ValidationError):
            Diagnosis(text="Hypertension", status="unknown")

    def test_rejects_uppercase_status(self) -> None:
        with pytest.raises(ValidationError):
            Diagnosis(text="Hypertension", status="ACTIVE")


class TestMedicationModel:
    def test_route_defaults_to_oral(self) -> None:
        med = Medication(name="Metformin")
        assert med.route == "oral"

    def test_all_optional_fields_are_none(self) -> None:
        med = Medication(name="Albuterol", route="inhaled")
        assert med.dosage is None
        assert med.frequency is None


class TestValidateExtraction:
    def _make_extraction(self, **kwargs) -> ClinicalExtraction:
        defaults = {
            "note_id": "test_001",
            "patient_id": "p001",
            "visit_date": "2024-03-15",
            "icd_codes": [
                IcdCode(code="E11.9", description="Type 2 diabetes", confidence=0.9)
            ],
            "medications": [Medication(name="Metformin", dosage="500mg")],
            "diagnoses": [Diagnosis(text="Type 2 diabetes", status="active")],
            "procedures": [],
        }
        defaults.update(kwargs)
        return ClinicalExtraction(**defaults)

    def test_valid_extraction_passes(self) -> None:
        extraction = self._make_extraction()
        report = validate_extraction(extraction)
        assert report.is_valid

    def test_missing_patient_id_adds_issue(self) -> None:
        extraction = self._make_extraction(patient_id=None)
        report = validate_extraction(extraction)
        assert any("patient_id" in i for i in report.issues)

    def test_missing_visit_date_adds_issue(self) -> None:
        extraction = self._make_extraction(visit_date=None)
        report = validate_extraction(extraction)
        assert any("visit_date" in i for i in report.issues)

    def test_low_confidence_flags_needs_review(self) -> None:
        extraction = self._make_extraction(
            icd_codes=[IcdCode(code="E11.9", description="T2DM", confidence=0.3)]
        )
        report = validate_extraction(extraction, min_confidence=0.6)
        assert report.needs_review

    def test_avg_confidence_computed_correctly(self) -> None:
        extraction = self._make_extraction(
            icd_codes=[
                IcdCode(code="E11.9", description="T2DM", confidence=0.8),
                IcdCode(code="I10", description="HTN", confidence=0.6),
            ]
        )
        report = validate_extraction(extraction)
        assert abs(report.avg_confidence - 0.7) < 1e-6
