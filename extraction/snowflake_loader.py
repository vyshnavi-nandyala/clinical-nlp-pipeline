from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import snowflake.connector

from extraction.models import ClinicalExtraction


def _conn_params() -> dict[str, Any]:
    return {
        "account": os.environ["SNOWFLAKE_ACCOUNT"],
        "user": os.environ["SNOWFLAKE_USER"],
        "password": os.environ["SNOWFLAKE_PASSWORD"],
        "database": os.environ.get("SNOWFLAKE_DATABASE", "CLINICAL_NLP"),
        "warehouse": os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        "role": os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"),
        "schema": "RAW",
    }


class SnowflakeLoader:
    def __init__(self) -> None:
        self._params = _conn_params()

    def _connect(self) -> snowflake.connector.SnowflakeConnection:
        return snowflake.connector.connect(**self._params)

    def note_exists(self, note_id: str) -> bool:
        conn = self._connect()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT COUNT(1) FROM RAW.CLINICAL_NOTES WHERE NOTE_ID = %s", (note_id,)
            )
            row = cursor.fetchone()
            return bool(row and row[0] > 0)
        finally:
            cursor.close()
            conn.close()

    def get_loaded_note_ids(self) -> set[str]:
        conn = self._connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT NOTE_ID FROM RAW.CLINICAL_NOTES")
            return {row[0] for row in cursor.fetchall()}
        finally:
            cursor.close()
            conn.close()

    def load_note_metadata(
        self,
        note_id: str,
        patient_id: str | None,
        note_text: str,
        source_file: str,
        note_type: str,
        visit_date: str | None = None,
    ) -> None:
        if self.note_exists(note_id):
            return
        conn = self._connect()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO RAW.CLINICAL_NOTES
                    (NOTE_ID, PATIENT_ID, NOTE_TEXT, SOURCE_FILE, NOTE_TYPE, VISIT_DATE)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (note_id, patient_id, note_text, source_file, note_type, visit_date),
            )
            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def load_extraction(
        self,
        extraction: ClinicalExtraction,
        note_text: str = "",
        source_file: str = "",
        note_type: str = "unknown",
    ) -> None:
        extracted_at = extraction.extracted_at or datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO RAW.CLINICAL_NOTES
                    (NOTE_ID, PATIENT_ID, NOTE_TEXT, SOURCE_FILE, NOTE_TYPE, VISIT_DATE)
                SELECT %s, %s, %s, %s, %s, %s
                WHERE NOT EXISTS (
                    SELECT 1 FROM RAW.CLINICAL_NOTES WHERE NOTE_ID = %s
                )
                """,
                (
                    extraction.note_id,
                    extraction.patient_id,
                    note_text,
                    source_file,
                    note_type,
                    extraction.visit_date,
                    extraction.note_id,
                ),
            )

            for icd in extraction.icd_codes:
                cursor.execute(
                    """
                    INSERT INTO RAW.ICD_EXTRACTIONS
                        (NOTE_ID, ICD_CODE, DESCRIPTION, CONFIDENCE, EXTRACTED_AT, EXTRACTION_MODEL)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        extraction.note_id,
                        icd.code,
                        icd.description,
                        icd.confidence,
                        extracted_at,
                        extraction.extraction_model,
                    ),
                )

            for med in extraction.medications:
                cursor.execute(
                    """
                    INSERT INTO RAW.MEDICATION_EXTRACTIONS
                        (NOTE_ID, MEDICATION_NAME, DOSAGE, FREQUENCY, ROUTE, EXTRACTED_AT)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        extraction.note_id,
                        med.name,
                        med.dosage,
                        med.frequency,
                        med.route,
                        extracted_at,
                    ),
                )

            for diag in extraction.diagnoses:
                cursor.execute(
                    """
                    INSERT INTO RAW.DIAGNOSIS_EXTRACTIONS
                        (NOTE_ID, DIAGNOSIS_TEXT, ICD_CODE, STATUS, EXTRACTED_AT)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        extraction.note_id,
                        diag.text,
                        diag.icd_code,
                        diag.status,
                        extracted_at,
                    ),
                )

            for proc in extraction.procedures:
                cursor.execute(
                    """
                    INSERT INTO RAW.PROCEDURE_EXTRACTIONS
                        (NOTE_ID, PROCEDURE_NAME, CPT_CODE, PROCEDURE_DATE, EXTRACTED_AT)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        extraction.note_id,
                        proc.name,
                        proc.cpt_code,
                        proc.date,
                        extracted_at,
                    ),
                )

            conn.commit()
        finally:
            cursor.close()
            conn.close()

    def load_all(self, extractions: list[ClinicalExtraction]) -> int:
        loaded = 0
        for extraction in extractions:
            self.load_extraction(extraction)
            loaded += 1
        return loaded

    def load_all_pending(self) -> int:
        from pathlib import Path

        raw_dir = Path("data/raw/notes")
        loaded_ids = self.get_loaded_note_ids()
        pending = [
            p for p in raw_dir.glob("*.txt") if p.stem not in loaded_ids
        ]
        if not pending:
            return 0

        import asyncio

        from extraction.claude_extractor import ClaudeExtractor

        extractor = ClaudeExtractor()
        result = asyncio.run(extractor.extract_batch(pending))
        return self.load_all(result.successful)

    def query(self, sql: str, params: tuple | None = None) -> list[dict]:
        conn = self._connect()
        cursor = conn.cursor(snowflake.connector.DictCursor)
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()
