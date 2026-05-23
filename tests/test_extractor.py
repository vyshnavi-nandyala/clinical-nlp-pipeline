"""Tests for ClaudeExtractor: parsing, retry logic, and Pydantic validation."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from extraction.claude_extractor import ClaudeExtractor
from extraction.models import ClinicalExtraction, IcdCode


def _make_extraction_json(note_id: str = "test_001", extra: dict | None = None) -> str:
    base = {
        "note_id": note_id,
        "patient_id": "123e4567-e89b-12d3-a456-426614174000",
        "visit_date": "2024-03-15",
        "icd_codes": [
            {"code": "E11.9", "description": "Type 2 diabetes mellitus", "confidence": 0.95},
            {"code": "I10", "description": "Essential hypertension", "confidence": 0.88},
        ],
        "medications": [
            {"name": "Metformin", "dosage": "1000mg", "frequency": "twice daily", "route": "oral"}
        ],
        "diagnoses": [
            {"text": "Type 2 diabetes mellitus", "icd_code": "E11.9", "status": "active"}
        ],
        "procedures": [{"name": "HbA1c", "cpt_code": "83036", "date": "2024-03-15"}],
        "raw_text_length": 512,
        "extraction_model": "claude-sonnet-4-20250514",
        "extracted_at": "2024-03-15T10:00:00Z",
    }
    if extra:
        base.update(extra)
    return json.dumps(base)


def _wrap_extraction(json_str: str) -> str:
    return f"<extraction>{json_str}</extraction>"


class TestParseExtraction:
    def test_extracts_json_from_xml_tags(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        content = _wrap_extraction(_make_extraction_json("note_001"))
        result = extractor._parse_extraction(content, "note_001")
        assert isinstance(result, ClinicalExtraction)
        assert result.note_id == "note_001"
        assert len(result.icd_codes) == 2
        assert result.icd_codes[0].code == "E11.9"

    def test_falls_back_to_supplied_note_id_when_missing(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        data = json.loads(_make_extraction_json())
        data.pop("note_id")
        content = _wrap_extraction(json.dumps(data))
        result = extractor._parse_extraction(content, "fallback_id")
        assert result.note_id == "fallback_id"

    def test_raises_on_missing_extraction_tags(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        with pytest.raises(ValueError, match="No <extraction> tags"):
            extractor._parse_extraction("plain response with no tags", "note_001")

    def test_raises_on_invalid_json_inside_tags(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        with pytest.raises(json.JSONDecodeError):
            extractor._parse_extraction("<extraction>NOT JSON</extraction>", "note_001")

    def test_all_lists_are_optional_and_default_empty(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        minimal = json.dumps({"note_id": "n1", "raw_text_length": 10, "extraction_model": "test"})
        result = extractor._parse_extraction(_wrap_extraction(minimal), "n1")
        assert result.icd_codes == []
        assert result.medications == []


@pytest.mark.asyncio
class TestExtractSingleRetry:
    async def test_retry_on_bad_json_then_success(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)

        bad_response = MagicMock()
        bad_response.content = [MagicMock(text="<extraction>BROKEN{</extraction>")]

        good_json = _make_extraction_json("retry_note")
        good_response = MagicMock()
        good_response.content = [MagicMock(text=_wrap_extraction(good_json))]

        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(side_effect=[bad_response, good_response])
        extractor.client = mock_client
        extractor.model = "test-model"

        result = await extractor._extract_single("some note text", "retry_note", max_retries=2)
        assert result.note_id == "retry_note"
        assert mock_client.messages.create.call_count == 2

    async def test_exhausted_retries_raises(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)

        bad_response = MagicMock()
        bad_response.content = [MagicMock(text="no tags here")]

        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(return_value=bad_response)
        extractor.client = mock_client
        extractor.model = "test-model"

        with pytest.raises(ValueError, match="No <extraction> tags"):
            await extractor._extract_single("some text", "fail_note", max_retries=1)

        assert mock_client.messages.create.call_count == 2

    async def test_raw_text_length_is_populated(self) -> None:
        extractor = ClaudeExtractor.__new__(ClaudeExtractor)

        note_text = "Clinical note with content."
        good_json = _make_extraction_json("len_note")
        response = MagicMock()
        response.content = [MagicMock(text=_wrap_extraction(good_json))]

        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(return_value=response)
        extractor.client = mock_client
        extractor.model = "test-model"

        result = await extractor._extract_single(note_text, "len_note")
        assert result.raw_text_length == len(note_text)


@pytest.mark.asyncio
class TestExtractBatch:
    async def test_batch_returns_extraction_result(self, tmp_path) -> None:
        note = tmp_path / "note_batch_001.txt"
        note.write_text("Patient has Type 2 diabetes.")

        good_json = _make_extraction_json("note_batch_001")
        response = MagicMock()
        response.content = [MagicMock(text=_wrap_extraction(good_json))]

        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(return_value=response)

        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        extractor.client = mock_client
        extractor.model = "test-model"

        result = await extractor.extract_batch([note], max_concurrent=1)
        assert len(result.successful) == 1
        assert len(result.failed) == 0
        assert result.successful[0].note_id == "note_batch_001"

    async def test_batch_captures_failures_in_dead_letter(self, tmp_path) -> None:
        note = tmp_path / "bad_note.txt"
        note.write_text("Some note.")

        mock_client = MagicMock()
        mock_client.messages.create = AsyncMock(
            return_value=MagicMock(content=[MagicMock(text="no tags")])
        )

        extractor = ClaudeExtractor.__new__(ClaudeExtractor)
        extractor.client = mock_client
        extractor.model = "test-model"

        result = await extractor.extract_batch([note], max_concurrent=1)
        assert len(result.successful) == 0
        assert len(result.failed) == 1
        assert "bad_note" in result.failed[0]["note_id"]
