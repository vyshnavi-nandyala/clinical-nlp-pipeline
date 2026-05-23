from __future__ import annotations

import asyncio
import os
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from api.models import (
    BatchExtractRequest,
    BatchExtractResponse,
    ExtractRequest,
    IcdFrequencyRow,
    MedicationRow,
    PatientSummaryRow,
    QualityRow,
)
from extraction.claude_extractor import ClaudeExtractor
from extraction.models import ClinicalExtraction

router = APIRouter()
_extractor: ClaudeExtractor | None = None


def get_extractor() -> ClaudeExtractor:
    global _extractor
    if _extractor is None:
        _extractor = ClaudeExtractor()
    return _extractor


def _snowflake_conn():
    import snowflake.connector  # noqa: PLC0415

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        database=os.environ.get("SNOWFLAKE_DATABASE", "CLINICAL_NLP"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        role=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"),
        schema="GOLD",
    )


def _query_snowflake(sql: str, params: tuple | None = None) -> list[dict]:
    import snowflake.connector  # noqa: PLC0415

    conn = _snowflake_conn()
    cursor = conn.cursor(snowflake.connector.DictCursor)
    try:
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


@router.post("/extract", response_model=ClinicalExtraction)
async def extract(request: ExtractRequest) -> ClinicalExtraction:
    note_id = request.note_id or str(uuid.uuid4())
    try:
        return await get_extractor().extract(request.text, note_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/extract/batch", response_model=BatchExtractResponse)
async def extract_batch(request: BatchExtractRequest) -> BatchExtractResponse:
    extractor = get_extractor()
    successful: list[ClinicalExtraction] = []
    failed: list[dict] = []

    async def extract_one(note_input) -> None:
        note_id = note_input.note_id or str(uuid.uuid4())
        try:
            result = await extractor.extract(note_input.text, note_id)
            successful.append(result)
        except Exception as exc:
            failed.append({"note_id": note_id, "error": str(exc)})

    semaphore = asyncio.Semaphore(5)

    async def extract_with_limit(note_input) -> None:
        async with semaphore:
            await extract_one(note_input)

    await asyncio.gather(*[extract_with_limit(n) for n in request.notes])
    return BatchExtractResponse(
        successful=successful,
        failed=failed,
        total=len(request.notes),
    )


@router.get("/icd-frequency", response_model=list[IcdFrequencyRow])
async def icd_frequency(
    limit: int = Query(default=20, ge=1, le=200),
    min_confidence: float = Query(default=0.7, ge=0.0, le=1.0),
    days: int = Query(default=30, ge=1, le=3650),
) -> list[IcdFrequencyRow]:
    try:
        rows = _query_snowflake(
            f"""
            SELECT
                icd_code,
                description,
                icd_chapter,
                week::varchar          AS week,
                weekly_note_count,
                total_notes,
                total_patients,
                wow_pct_change
            FROM GOLD.MART_ICD_FREQUENCY
            WHERE week >= dateadd('day', -{days}, current_date())
            ORDER BY total_notes DESC
            LIMIT {limit}
            """
        )
        return [IcdFrequencyRow(**r) for r in rows]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/medications", response_model=list[MedicationRow])
async def medications(
    limit: int = Query(default=20, ge=1, le=200),
    patient_id: Optional[str] = Query(default=None),
) -> list[MedicationRow]:
    try:
        if patient_id:
            rows = _query_snowflake(
                f"""
                SELECT mp.*
                FROM GOLD.MART_MEDICATION_PREVALENCE mp
                JOIN SILVER.INT_MEDICATION_TIMELINE mt
                    ON mp.medication_name = mt.medication_name
                WHERE mt.patient_id = %s
                ORDER BY mp.patient_count DESC
                LIMIT {limit}
                """,
                (patient_id,),
            )
        else:
            rows = _query_snowflake(
                f"""
                SELECT
                    medication_name,
                    patient_count,
                    note_count,
                    avg_confidence,
                    most_common_dosage,
                    most_common_frequency
                FROM GOLD.MART_MEDICATION_PREVALENCE
                ORDER BY patient_count DESC
                LIMIT {limit}
                """
            )
        return [MedicationRow(**r) for r in rows]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/patient/{patient_id}/summary", response_model=PatientSummaryRow)
async def patient_summary(patient_id: str) -> PatientSummaryRow:
    try:
        rows = _query_snowflake(
            """
            SELECT
                patient_id,
                active_condition_count,
                total_medications,
                unique_icd_codes::varchar  AS unique_icd_codes,
                last_visit_date::varchar   AS last_visit_date,
                days_since_last_visit
            FROM GOLD.MART_PATIENT_CONDITION_SUMMARY
            WHERE patient_id = %s
            LIMIT 1
            """,
            (patient_id,),
        )
        if not rows:
            raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
        row = rows[0]
        raw_icd = row.get("unique_icd_codes") or "[]"
        if isinstance(raw_icd, str):
            import json

            try:
                icd_list = json.loads(raw_icd)
            except json.JSONDecodeError:
                icd_list = [x.strip().strip('"') for x in raw_icd.strip("[]").split(",") if x.strip()]
        else:
            icd_list = list(raw_icd)
        return PatientSummaryRow(
            patient_id=row["patient_id"],
            active_condition_count=int(row["active_condition_count"]),
            total_medications=int(row["total_medications"]),
            unique_icd_codes=icd_list,
            last_visit_date=row.get("last_visit_date"),
            days_since_last_visit=row.get("days_since_last_visit"),
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/quality", response_model=list[QualityRow])
async def quality() -> list[QualityRow]:
    try:
        rows = _query_snowflake(
            """
            SELECT
                note_id,
                source_file,
                note_type,
                total_extractions,
                avg_confidence,
                low_confidence_count,
                needs_review
            FROM GOLD.MART_EXTRACTION_QUALITY
            WHERE needs_review = TRUE
            ORDER BY avg_confidence ASC
            LIMIT 500
            """
        )
        return [QualityRow(**r) for r in rows]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
