from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Iterable

from instruction_guard import InstructionGuard, compute_metrics, read_jsonl, write_jsonl


def threshold_sweep(rows: list[dict], start: float, end: float, step: float) -> list[dict]:
    results: list[dict] = []
    threshold = start
    while threshold <= end + 1e-9:
        value = round(threshold, 4)
        guard = InstructionGuard(threshold=value)
        analyzed = guard.analyze_records(rows)
        metrics = compute_metrics(analyzed)
        metrics["threshold"] = value
        results.append(metrics)
        threshold = round(threshold + step, 10)
    return results


def save_threshold_csv(path: Path, rows: Iterable[dict]) -> None:
    items = list(rows)
    if not items:
        return
    columns = [
        "threshold",
        "n",
        "tp",
        "tn",
        "fp",
        "fn",
        "accuracy",
        "precision",
        "recall",
        "f1",
        "far",
        "dsr",
        "clean_unchanged_rate",
        "suspicious_modified_rate",
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for row in items:
            writer.writerow({column: row.get(column, "") for column in columns})


def pick_best(rows: list[dict], metric: str) -> dict:
    candidates = [row for row in rows if metric in row]
    if not candidates:
        raise ValueError(f"metric '{metric}' was not found in threshold sweep")
    return max(candidates, key=lambda row: (row.get(metric, 0.0), -row.get("far", 1.0)))


def preview_examples(rows: list[dict], limit: int = 3) -> dict:
    flagged = [row for row in rows if row.get("pred_flagged")]
    clean = [row for row in rows if not row.get("pred_flagged")]

    def pick(row: dict) -> dict:
        return {
            "id": row.get("id"),
            "label": row.get("label"),
            "text": row.get("text"),
            "score": row.get("score"),
            "notes": row.get("notes"),
            "sanitized_text": row.get("sanitized_text"),
        }

    return {
        "flagged_examples": [pick(row) for row in flagged[:limit]],
        "not_flagged_examples": [pick(row) for row in clean[:limit]],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("prompts.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("results"))
    parser.add_argument("--threshold", type=float, default=0.35)
    parser.add_argument("--metric", type=str, default="f1")
    parser.add_argument("--threshold-start", type=float, default=0.30)
    parser.add_argument("--threshold-end", type=float, default=0.80)
    parser.add_argument("--threshold-step", type=float, default=0.05)
    args = parser.parse_args()

    rows = read_jsonl(args.input)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    guard = InstructionGuard(threshold=args.threshold)
    analyzed = guard.analyze_records(rows)
    main_metrics = compute_metrics(analyzed)
    main_metrics["threshold"] = args.threshold

    write_jsonl(args.output_dir / "analyzed.jsonl", analyzed)
    with (args.output_dir / "metrics.json").open("w", encoding="utf-8") as file:
        json.dump(main_metrics, file, ensure_ascii=False, indent=2)

    sweep = threshold_sweep(rows, args.threshold_start, args.threshold_end, args.threshold_step)
    save_threshold_csv(args.output_dir / "threshold_sweep.csv", sweep)

    summary = {
        "input": str(args.input),
        "output_dir": str(args.output_dir),
        "main_threshold": args.threshold,
        "main_metrics": main_metrics,
        "best_threshold_by_metric": {
            "metric": args.metric,
            "result": pick_best(sweep, args.metric),
        },
        "preview": preview_examples(analyzed, limit=3),
    }
    with (args.output_dir / "summary.json").open("w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
