from __future__ import annotations

import os
import time

import boto3


class TextractClient:
    def __init__(self) -> None:
        region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        self.textract = boto3.client("textract", region_name=region)
        self.s3 = boto3.client("s3", region_name=region)

    def extract_text_from_s3(self, bucket: str, key: str) -> str:
        if key.endswith(".txt"):
            response = self.s3.get_object(Bucket=bucket, Key=key)
            return response["Body"].read().decode("utf-8")
        response = self.textract.start_document_text_detection(
            DocumentLocation={"S3Object": {"Bucket": bucket, "Name": key}}
        )
        job_id: str = response["JobId"]
        return self._wait_for_job(job_id)

    def _wait_for_job(self, job_id: str, max_wait: int = 300, poll_interval: int = 5) -> str:
        deadline = time.time() + max_wait
        while time.time() < deadline:
            response = self.textract.get_document_text_detection(JobId=job_id)
            status: str = response["JobStatus"]
            if status == "SUCCEEDED":
                return self._collect_pages(job_id, response)
            if status == "FAILED":
                raise RuntimeError(f"Textract job {job_id} failed: {response.get('StatusMessage')}")
            time.sleep(poll_interval)
        raise TimeoutError(f"Textract job {job_id} did not complete within {max_wait}s")

    def _collect_pages(self, job_id: str, first_response: dict) -> str:
        blocks = list(first_response.get("Blocks", []))
        next_token: str | None = first_response.get("NextToken")
        while next_token:
            page = self.textract.get_document_text_detection(JobId=job_id, NextToken=next_token)
            blocks.extend(page.get("Blocks", []))
            next_token = page.get("NextToken")
        lines = [b["Text"] for b in blocks if b.get("BlockType") == "LINE"]
        return "\n".join(lines)

    def save_text_to_s3(self, bucket: str, key: str, text: str) -> None:
        self.s3.put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"))
