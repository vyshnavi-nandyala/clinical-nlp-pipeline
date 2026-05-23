"""Shared pytest fixtures for the clinical-nlp-pipeline test suite."""
from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def dummy_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject placeholder env vars so imports that read os.environ don't fail."""
    defaults = {
        "ANTHROPIC_API_KEY": "placeholder-not-a-real-key",
        "AWS_DEFAULT_REGION": "us-east-1",
        "CLINICAL_S3_BUCKET": "clinical-nlp-test-bucket",
        "SNOWFLAKE_ACCOUNT": "placeholder.us-east-1",
        "SNOWFLAKE_USER": "placeholder_user",
        "SNOWFLAKE_DATABASE": "CLINICAL_NLP",
        "SNOWFLAKE_WAREHOUSE": "COMPUTE_WH",
        "SNOWFLAKE_ROLE": "SYSADMIN",
    }
    for key, val in defaults.items():
        if key not in os.environ:
            monkeypatch.setenv(key, val)
