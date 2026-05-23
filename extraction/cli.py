"""Command-line entry point: python -m extraction.cli --mode batch"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def run_batch(input_dir: str, load: bool = True) -> None:
    from extraction.claude_extractor import ClaudeExtractor
    from extraction.snowflake_loader import SnowflakeLoader

    note_dir = Path(input_dir)
    paths = sorted(note_dir.glob("*.txt"))
    if not paths:
        logger.warning("No .txt files found in %s", input_dir)
        sys.exit(0)

    logger.info("Extracting %d notes from %s", len(paths), input_dir)
    extractor = ClaudeExtractor()
    result = asyncio.run(extractor.extract_batch(paths, max_concurrent=5))

    logger.info(
        "Extraction complete: %d successful, %d failed",
        len(result.successful),
        len(result.failed),
    )

    if result.failed:
        for f in result.failed:
            logger.warning("Failed: %s — %s", f.get("note_id"), f.get("error"))

    if load and result.successful:
        loader = SnowflakeLoader()
        n = loader.load_all(result.successful)
        logger.info("Loaded %d extractions to Snowflake", n)


def run_single(note_path: str, load: bool = True) -> None:
    from extraction.claude_extractor import ClaudeExtractor
    from extraction.snowflake_loader import SnowflakeLoader

    path = Path(note_path)
    extractor = ClaudeExtractor()
    extraction = asyncio.run(extractor.extract(path.read_text(), path.stem))
    logger.info("Extracted note %s: %d ICD codes, %d medications",
                extraction.note_id, len(extraction.icd_codes), len(extraction.medications))

    if load:
        loader = SnowflakeLoader()
        loader.load_extraction(extraction)
        logger.info("Loaded to Snowflake")


def main() -> None:
    parser = argparse.ArgumentParser(description="Clinical NLP extraction CLI")
    parser.add_argument("--mode", choices=["batch", "single"], default="batch")
    parser.add_argument("--input-dir", default="data/raw/notes", help="Directory for batch mode")
    parser.add_argument("--note", help="Path to single note file for single mode")
    parser.add_argument("--no-load", action="store_true", help="Skip Snowflake load")
    args = parser.parse_args()

    if args.mode == "batch":
        run_batch(args.input_dir, load=not args.no_load)
    else:
        if not args.note:
            parser.error("--note is required for single mode")
        run_single(args.note, load=not args.no_load)


if __name__ == "__main__":
    main()
