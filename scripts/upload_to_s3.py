"""Upload generated clinical notes to S3 raw prefix.

Usage:
    python scripts/upload_to_s3.py [--input-dir data/raw/notes] [--prefix raw/notes/]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import boto3
from dotenv import load_dotenv

load_dotenv()

INDEX_FILE = Path("data/raw/.upload_index.json")


def load_index() -> set[str]:
    if INDEX_FILE.exists():
        return set(json.loads(INDEX_FILE.read_text()))
    return set()


def save_index(uploaded: set[str]) -> None:
    INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(sorted(uploaded)))


def upload_notes(
    input_dir: str = "data/raw/notes",
    prefix: str = "raw/notes/",
    bucket: str | None = None,
) -> None:
    bucket = bucket or os.environ.get("CLINICAL_S3_BUCKET", "clinical-nlp-pipeline-raw")
    region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
    s3 = boto3.client("s3", region_name=region)

    note_dir = Path(input_dir)
    if not note_dir.exists():
        print(f"Input directory {note_dir} does not exist. Run make generate first.")
        sys.exit(1)

    files = list(note_dir.glob("*"))
    if not files:
        print("No files to upload.")
        return

    already_uploaded = load_index()
    to_upload = [f for f in files if f.name not in already_uploaded and f.suffix in {".txt", ".pdf"}]

    if not to_upload:
        print(f"All {len(already_uploaded)} files already uploaded.")
        return

    print(f"Uploading {len(to_upload)} files to s3://{bucket}/{prefix}")
    newly_uploaded: set[str] = set()

    for idx, file_path in enumerate(to_upload, 1):
        s3_key = f"{prefix}{file_path.name}"
        content_type = "application/pdf" if file_path.suffix == ".pdf" else "text/plain"
        try:
            s3.upload_file(
                str(file_path),
                bucket,
                s3_key,
                ExtraArgs={"ContentType": content_type},
            )
            newly_uploaded.add(file_path.name)
            if idx % 50 == 0 or idx == len(to_upload):
                print(f"  Uploaded {idx}/{len(to_upload)}")
        except Exception as exc:
            print(f"  ERROR uploading {file_path.name}: {exc}")

    save_index(already_uploaded | newly_uploaded)
    print(f"Done. {len(newly_uploaded)} files uploaded.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload clinical notes to S3")
    parser.add_argument("--input-dir", default="data/raw/notes")
    parser.add_argument("--prefix", default="raw/notes/")
    parser.add_argument("--bucket", default=None)
    args = parser.parse_args()
    upload_notes(args.input_dir, args.prefix, args.bucket)


if __name__ == "__main__":
    main()
