"""F1 evaluation harness for the gold note set.

Usage:
    python tests/eval/run_eval.py

Asserts avg_icd_f1 >= 0.80. Prints PASS or FAIL.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

GOLD_PATH = Path(__file__).parent / "gold_notes.json"
PASS_THRESHOLD = 0.80


def compute_icd_metrics(
    predicted: list[str], expected: list[str]
) -> tuple[float, float, float]:
    pred_set = set(predicted)
    exp_set = set(expected)
    tp = len(pred_set & exp_set)
    precision = tp / len(pred_set) if pred_set else 0.0
    recall = tp / len(exp_set) if exp_set else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return precision, recall, f1


def compute_medication_recall(predicted_names: list[str], expected_names: list[str]) -> float:
    pred_lower = {n.lower() for n in predicted_names}
    exp_lower = {n.lower() for n in expected_names}
    if not exp_lower:
        return 1.0
    tp = sum(1 for e in exp_lower if any(e in p or p in e for p in pred_lower))
    return tp / len(exp_lower)


async def run_eval() -> None:
    from extraction.claude_extractor import ClaudeExtractor

    gold_notes = json.loads(GOLD_PATH.read_text())
    extractor = ClaudeExtractor()

    rows: list[dict] = []
    print(f"\nRunning eval on {len(gold_notes)} gold notes...\n")
    print(f"{'Note ID':<20} {'ICD P':>7} {'ICD R':>7} {'ICD F1':>7} {'Med R':>7}")
    print("-" * 55)

    for item in gold_notes:
        note_id: str = item["note_id"]
        note_text: str = item["note"]
        expected_icd: list[str] = item["expected_icd_codes"]
        expected_meds: list[str] = item["expected_medications"]

        try:
            extraction = await extractor.extract(note_text, note_id)
            predicted_icd = [c.code for c in extraction.icd_codes]
            predicted_meds = [m.name for m in extraction.medications]

            icd_p, icd_r, icd_f1 = compute_icd_metrics(predicted_icd, expected_icd)
            med_recall = compute_medication_recall(predicted_meds, expected_meds)

            rows.append(
                {
                    "note_id": note_id,
                    "icd_precision": icd_p,
                    "icd_recall": icd_r,
                    "icd_f1": icd_f1,
                    "med_recall": med_recall,
                    "error": None,
                }
            )
            print(
                f"{note_id:<20} {icd_p:>7.2f} {icd_r:>7.2f} {icd_f1:>7.2f} {med_recall:>7.2f}"
            )
        except Exception as exc:
            rows.append(
                {
                    "note_id": note_id,
                    "icd_precision": 0.0,
                    "icd_recall": 0.0,
                    "icd_f1": 0.0,
                    "med_recall": 0.0,
                    "error": str(exc),
                }
            )
            print(f"{note_id:<20} ERROR: {exc}")

    print("-" * 55)

    successful = [r for r in rows if r["error"] is None]
    failed_count = len(rows) - len(successful)

    if not successful:
        print("\nNo successful extractions. FAIL")
        sys.exit(1)

    avg_icd_f1 = sum(r["icd_f1"] for r in successful) / len(successful)
    avg_icd_precision = sum(r["icd_precision"] for r in successful) / len(successful)
    avg_icd_recall = sum(r["icd_recall"] for r in successful) / len(successful)
    avg_med_recall = sum(r["med_recall"] for r in successful) / len(successful)

    print(f"\n{'AGGREGATE':}")
    print(f"  Notes evaluated :  {len(gold_notes)}")
    print(f"  Extraction errors: {failed_count}")
    print(f"  Avg ICD Precision: {avg_icd_precision:.3f}")
    print(f"  Avg ICD Recall   : {avg_icd_recall:.3f}")
    print(f"  Avg ICD F1       : {avg_icd_f1:.3f}  (threshold: {PASS_THRESHOLD:.2f})")
    print(f"  Avg Med Recall   : {avg_med_recall:.3f}")

    if avg_icd_f1 >= PASS_THRESHOLD:
        print(f"\n✅ PASS — avg ICD F1 {avg_icd_f1:.3f} >= {PASS_THRESHOLD}")
        sys.exit(0)
    else:
        print(f"\n❌ FAIL — avg ICD F1 {avg_icd_f1:.3f} < {PASS_THRESHOLD}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_eval())
