"""Daily clinical NLP extraction pipeline DAG."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
from datetime import datetime

import pendulum
import requests
from airflow.decorators import dag, task

log = logging.getLogger(__name__)


@dag(
    dag_id="clinical_pipeline",
    schedule="@daily",
    start_date=pendulum.datetime(2024, 1, 1, tz="UTC"),
    catchup=False,
    tags=["healthcare", "nlp"],
    doc_md="""
    ## Clinical NLP Extraction Pipeline

    Daily pipeline that:
    1. Scans S3 for unprocessed clinical notes
    2. Runs AWS Textract on PDF notes
    3. Extracts entities (ICD codes, medications, diagnoses) using Claude
    4. Loads results to Snowflake RAW tables
    5. Runs dbt to refresh silver/gold marts
    6. Validates extraction quality
    7. Sends Slack notification with summary
    """,
)
def clinical_pipeline() -> None:

    @task()
    def scan_s3_for_new_notes() -> list[str]:
        import boto3
        import snowflake.connector

        bucket = os.environ["CLINICAL_S3_BUCKET"]
        prefix = "raw/notes/"
        region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")

        s3 = boto3.client("s3", region_name=region)
        paginator = s3.get_paginator("list_objects_v2")
        s3_keys: set[str] = set()
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key.endswith(".txt") or key.endswith(".pdf"):
                    s3_keys.add(key)

        conn = snowflake.connector.connect(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            password=os.environ["SNOWFLAKE_PASSWORD"],
            database=os.environ.get("SNOWFLAKE_DATABASE", "CLINICAL_NLP"),
            warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
            role=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"),
            schema="RAW",
        )
        cursor = conn.cursor()
        cursor.execute("SELECT source_file FROM RAW.CLINICAL_NOTES WHERE source_file IS NOT NULL")
        already_loaded = {row[0] for row in cursor.fetchall()}
        cursor.close()
        conn.close()

        new_keys = [k for k in sorted(s3_keys) if k not in already_loaded]
        log.info("Found %d new notes to process (of %d total in S3)", len(new_keys), len(s3_keys))
        return new_keys

    @task()
    def run_textract(note_keys: list[str]) -> list[str]:
        import boto3

        bucket = os.environ["CLINICAL_S3_BUCKET"]
        region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        s3 = boto3.client("s3", region_name=region)

        from extraction.textract_client import TextractClient
        client = TextractClient()

        text_keys: list[str] = []
        for key in note_keys:
            if key.endswith(".txt"):
                text_keys.append(key)
                continue
            try:
                text = client.extract_text_from_s3(bucket, key)
                text_key = key.replace("raw/notes/", "raw/textract/").replace(".pdf", ".txt")
                client.save_text_to_s3(bucket, text_key, text)
                text_keys.append(text_key)
                log.info("Textract processed: %s → %s", key, text_key)
            except Exception as exc:
                log.error("Textract failed for %s: %s", key, exc)

        return text_keys

    @task()
    def run_claude_extraction(text_keys: list[str]) -> dict:
        import boto3
        from pathlib import Path
        import tempfile

        from extraction.claude_extractor import ClaudeExtractor

        if not text_keys:
            return {"successful": 0, "failed": 0}

        bucket = os.environ["CLINICAL_S3_BUCKET"]
        region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        s3 = boto3.client("s3", region_name=region)

        extractor = ClaudeExtractor()

        with tempfile.TemporaryDirectory() as tmpdir:
            local_paths: list[Path] = []
            for key in text_keys:
                local_file = Path(tmpdir) / Path(key).name
                s3.download_file(bucket, key, str(local_file))
                local_paths.append(local_file)

            result = asyncio.run(extractor.extract_batch(local_paths, max_concurrent=5))

        log.info(
            "Claude extraction complete: %d successful, %d failed",
            len(result.successful),
            len(result.failed),
        )
        for failed in result.failed:
            log.warning("Extraction failed: %s", json.dumps(failed))

        os.environ["_PENDING_EXTRACTIONS"] = json.dumps(
            [e.model_dump() for e in result.successful]
        )
        return {"successful": len(result.successful), "failed": len(result.failed)}

    @task()
    def load_to_snowflake() -> int:
        from extraction.models import ClinicalExtraction
        from extraction.snowflake_loader import SnowflakeLoader

        raw = os.environ.get("_PENDING_EXTRACTIONS", "[]")
        extractions_data = json.loads(raw)
        if not extractions_data:
            log.info("No extractions to load")
            return 0

        loader = SnowflakeLoader()
        extractions = [ClinicalExtraction(**d) for d in extractions_data]
        n = loader.load_all(extractions)
        log.info("Loaded %d extractions to Snowflake", n)
        return n

    @task()
    def run_dbt_build() -> None:
        result = subprocess.run(
            ["dbt", "build", "--project-dir", "dbt/", "--select", "tag:clinical"],
            capture_output=True,
            text=True,
            check=False,
        )
        log.info("dbt stdout: %s", result.stdout[-2000:])
        if result.returncode != 0:
            log.error("dbt stderr: %s", result.stderr[-2000:])
            raise RuntimeError(f"dbt build failed with exit code {result.returncode}")

    @task()
    def run_quality_checks() -> dict:
        import snowflake.connector

        conn = snowflake.connector.connect(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            password=os.environ["SNOWFLAKE_PASSWORD"],
            database=os.environ.get("SNOWFLAKE_DATABASE", "CLINICAL_NLP"),
            warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
            role=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"),
            schema="GOLD",
        )
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN needs_review THEN 1 ELSE 0 END) AS flagged "
            "FROM GOLD.MART_EXTRACTION_QUALITY"
        )
        row = cursor.fetchone()
        cursor.close()
        conn.close()

        total = row[0] if row else 0
        flagged = row[1] if row else 0
        pct = (flagged / total * 100) if total > 0 else 0.0

        log.info("Quality check: %d/%d notes flagged (%.1f%%)", flagged, total, pct)
        if pct > 10.0:
            raise ValueError(
                f"Quality threshold exceeded: {pct:.1f}% of notes need review (limit: 10%)"
            )
        return {"total_notes": total, "flagged": flagged, "pct_flagged": round(pct, 2)}

    @task()
    def send_notification(stats: dict) -> None:
        webhook_url = os.environ.get("SLACK_WEBHOOK_URL", "")
        if not webhook_url:
            log.warning("SLACK_WEBHOOK_URL not set; skipping notification")
            return

        message = (
            f"✅ *Clinical NLP Pipeline* completed at {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n"
            f"• Notes processed: {stats.get('total_notes', 'N/A')}\n"
            f"• Flagged for review: {stats.get('flagged', 'N/A')} ({stats.get('pct_flagged', 0):.1f}%)\n"
        )
        try:
            resp = requests.post(webhook_url, json={"text": message}, timeout=10)
            resp.raise_for_status()
        except Exception as exc:
            log.error("Slack notification failed: %s", exc)

    keys = scan_s3_for_new_notes()
    text_keys = run_textract(keys)
    extraction_stats = run_claude_extraction(text_keys)
    load_to_snowflake()
    run_dbt_build()
    quality_stats = run_quality_checks()
    send_notification(quality_stats)


clinical_pipeline()
