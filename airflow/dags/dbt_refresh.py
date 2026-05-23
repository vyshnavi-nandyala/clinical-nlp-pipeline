"""Hourly dbt mart refresh DAG."""
from __future__ import annotations

import logging
import subprocess

import pendulum
from airflow.decorators import dag, task

log = logging.getLogger(__name__)


@dag(
    dag_id="dbt_mart_refresh",
    schedule="0 * * * *",
    start_date=pendulum.datetime(2024, 1, 1, tz="UTC"),
    catchup=False,
    tags=["healthcare", "dbt"],
    doc_md="""
    ## dbt Mart Refresh (Hourly)

    Runs `dbt build --select tag:clinical` every hour to keep silver and gold
    marts up to date with any new extractions loaded by the daily clinical_pipeline DAG.
    """,
)
def dbt_mart_refresh() -> None:

    @task()
    def refresh_silver_models() -> None:
        result = subprocess.run(
            [
                "dbt", "build",
                "--project-dir", "dbt/",
                "--select", "tag:clinical,config.materialized:table",
                "--models", "staging intermediate",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        log.info("dbt silver stdout: %s", result.stdout[-2000:])
        if result.returncode != 0:
            log.error("dbt silver stderr: %s", result.stderr[-1000:])
            raise RuntimeError(f"dbt silver refresh failed (exit {result.returncode})")

    @task()
    def refresh_gold_marts() -> None:
        result = subprocess.run(
            [
                "dbt", "build",
                "--project-dir", "dbt/",
                "--select", "tag:clinical",
                "--models", "marts",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        log.info("dbt gold stdout: %s", result.stdout[-2000:])
        if result.returncode != 0:
            log.error("dbt gold stderr: %s", result.stderr[-1000:])
            raise RuntimeError(f"dbt gold refresh failed (exit {result.returncode})")

    @task()
    def run_dbt_tests() -> None:
        result = subprocess.run(
            ["dbt", "test", "--project-dir", "dbt/", "--select", "tag:clinical"],
            capture_output=True,
            text=True,
            check=False,
        )
        log.info("dbt test stdout: %s", result.stdout[-2000:])
        if result.returncode != 0:
            log.warning("dbt tests reported failures: %s", result.stderr[-500:])

    silver = refresh_silver_models()
    gold = refresh_gold_marts()
    tests = run_dbt_tests()

    silver >> gold >> tests


dbt_mart_refresh()
