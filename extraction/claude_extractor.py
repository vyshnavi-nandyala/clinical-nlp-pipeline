from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from pydantic import ValidationError

from extraction.models import ClinicalExtraction, ExtractionResult

SYSTEM_PROMPT = """You are a clinical NLP expert. Extract medical entities from clinical notes with precision.

Return ONLY a JSON object inside <extraction> tags with this exact schema:
<extraction>
{
  "note_id": "string",
  "patient_id": "string or null",
  "visit_date": "YYYY-MM-DD or null",
  "icd_codes": [
    {"code": "X00.0", "description": "full description", "confidence": 0.95}
  ],
  "medications": [
    {"name": "string", "dosage": "string or null", "frequency": "string or null", "route": "oral"}
  ],
  "diagnoses": [
    {"text": "string", "icd_code": "X00.0 or null", "status": "active"}
  ],
  "procedures": [
    {"name": "string", "cpt_code": "string or null", "date": "YYYY-MM-DD or null"}
  ],
  "raw_text_length": 0,
  "extraction_model": "claude-sonnet-4-20250514",
  "extracted_at": "2024-01-01T00:00:00Z"
}
</extraction>

Rules:
- confidence must be a float between 0.0 and 1.0
- Only extract information explicitly stated in the note — never infer or guess
- ICD codes must be valid ICD-10 format: one uppercase letter followed by 2 digits, optionally a dot and 1-4 alphanumeric chars (e.g. E11.9, I10, J44.1)
- status must be exactly one of: "active", "resolved", or "suspected"
- visit_date must be YYYY-MM-DD or null
- If a field is missing or unclear, use null
- raw_text_length is the character count of the input note
- extracted_at must be the current UTC timestamp in ISO 8601 format
- Do not invent ICD codes or medications that are not clearly mentioned
"""


class ClaudeExtractor:
    def __init__(self, model: str = "claude-sonnet-4-20250514") -> None:
        self.client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.model = model

    def _parse_extraction(self, content: str, note_id: str) -> ClinicalExtraction:
        match = re.search(r"<extraction>(.*?)</extraction>", content, re.DOTALL)
        if not match:
            raise ValueError("No <extraction> tags found in Claude response")
        json_str = match.group(1).strip()
        data = json.loads(json_str)
        data["note_id"] = data.get("note_id") or note_id
        return ClinicalExtraction(**data)

    async def _extract_single(
        self,
        text: str,
        note_id: str,
        max_retries: int = 2,
    ) -> ClinicalExtraction:
        messages: list[dict] = [
            {
                "role": "user",
                "content": f"Extract clinical entities from this note:\n\n{text}",
            }
        ]

        last_error: Exception = RuntimeError("No attempts made")
        for attempt in range(max_retries + 1):
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            assistant_content = response.content[0].text

            try:
                extraction = self._parse_extraction(assistant_content, note_id)
                extraction.raw_text_length = len(text)
                extraction.extracted_at = datetime.now(timezone.utc).isoformat()
                return extraction
            except (json.JSONDecodeError, ValueError, ValidationError) as exc:
                last_error = exc
                if attempt < max_retries:
                    messages.append({"role": "assistant", "content": assistant_content})
                    messages.append({"role": "user", "content": f"Fix the JSON: {exc}"})

        raise last_error

    async def extract(self, text: str, note_id: str | None = None) -> ClinicalExtraction:
        note_id = note_id or str(uuid.uuid4())
        return await self._extract_single(text, note_id)

    async def extract_batch(
        self,
        note_paths: list[Path],
        max_concurrent: int = 5,
    ) -> ExtractionResult:
        semaphore = asyncio.Semaphore(max_concurrent)

        async def extract_with_semaphore(
            path: Path,
        ) -> tuple[ClinicalExtraction | None, dict | None]:
            async with semaphore:
                try:
                    text = path.read_text(encoding="utf-8")
                    note_id = path.stem
                    extraction = await self._extract_single(text, note_id)
                    return extraction, None
                except Exception as exc:
                    return None, {"path": str(path), "error": str(exc), "note_id": path.stem}

        tasks = [extract_with_semaphore(p) for p in note_paths]
        results = await asyncio.gather(*tasks)

        successful = [r[0] for r in results if r[0] is not None]
        failed = [r[1] for r in results if r[1] is not None]
        return ExtractionResult(successful=successful, failed=failed)
