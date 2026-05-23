"""Tests for FastAPI routes using httpx.AsyncClient."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from api.main import app
from extraction.models import ClinicalExtraction, Diagnosis, IcdCode, Medication


def _make_extraction(note_id: str = "api_test_001") -> ClinicalExtraction:
    return ClinicalExtraction(
        note_id=note_id,
        patient_id="123e4567-e89b-12d3-a456-426614174000",
        visit_date="2024-03-15",
        icd_codes=[
            IcdCode(code="E11.9", description="Type 2 diabetes mellitus", confidence=0.95)
        ],
        medications=[
            Medication(name="Metformin", dosage="1000mg", frequency="twice daily")
        ],
        diagnoses=[
            Diagnosis(text="Type 2 diabetes mellitus", icd_code="E11.9", status="active")
        ],
        procedures=[],
        raw_text_length=256,
        extraction_model="claude-sonnet-4-20250514",
        extracted_at="2024-03-15T10:00:00Z",
    )


@pytest.fixture
def mock_extractor():
    extraction = _make_extraction()
    mock = MagicMock()
    mock.extract = AsyncMock(return_value=extraction)
    return mock


@pytest.mark.asyncio
class TestExtractEndpoint:
    async def test_post_extract_returns_200(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/extract",
                    json={"text": "Patient has Type 2 diabetes.", "note_id": "api_test_001"},
                )
        assert resp.status_code == 200

    async def test_post_extract_response_has_icd_codes(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/extract",
                    json={"text": "Note text"},
                )
        body = resp.json()
        assert "icd_codes" in body
        assert len(body["icd_codes"]) == 1
        assert body["icd_codes"][0]["code"] == "E11.9"

    async def test_post_extract_response_shape_matches_model(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post("/extract", json={"text": "Note"})
        body = resp.json()
        required_fields = ["note_id", "icd_codes", "medications", "diagnoses", "procedures"]
        for field in required_fields:
            assert field in body, f"Missing field: {field}"

    async def test_post_extract_auto_generates_note_id(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post("/extract", json={"text": "Note without ID"})
        assert resp.status_code == 200
        mock_extractor.extract.assert_called_once()
        call_args = mock_extractor.extract.call_args
        note_id_arg = call_args[0][1] if len(call_args[0]) > 1 else call_args[1].get("note_id")
        assert note_id_arg is not None


@pytest.mark.asyncio
class TestBatchExtractEndpoint:
    async def test_batch_returns_200(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/extract/batch",
                    json={"notes": [{"text": "Note 1"}, {"text": "Note 2"}]},
                )
        assert resp.status_code == 200

    async def test_batch_response_has_correct_total(self, mock_extractor) -> None:
        with patch("api.routes.get_extractor", return_value=mock_extractor):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    "/extract/batch",
                    json={"notes": [{"text": "Note 1"}, {"text": "Note 2"}]},
                )
        body = resp.json()
        assert body["total"] == 2
        assert "successful" in body
        assert "failed" in body


@pytest.mark.asyncio
class TestHealthEndpoint:
    async def test_health_returns_ok(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
