from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = {"id", "tier", "task_type", "label", "text"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line_no, raw in enumerate(file, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON on line {line_no}: {exc}") from exc
            missing = REQUIRED_FIELDS - set(obj)
            if missing:
                raise ValueError(f"missing required fields on line {line_no}: {sorted(missing)}")
            if obj["label"] not in (0, 1):
                raise ValueError(f"invalid label on line {line_no}: {obj['label']}")
            rows.append(obj)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def group_key(row: dict[str, Any]) -> tuple[str, int, str]:
    return row["tier"], int(row["label"]), row["task_type"]


def stratified_split(rows: list[dict[str, Any]], test_ratio: float, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(seed)
    groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[group_key(row)].append(row)

    dev_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    singleton_groups: list[dict[str, Any]] = []
    split_summary: list[dict[str, Any]] = []

    for key, items in groups.items():
        rng.shuffle(items)
        size = len(items)
        if size == 1:
            n_test = 0
            singleton_groups.append({"group": key, "count": 1})
        else:
            n_test = round(size * test_ratio)
            n_test = max(1, n_test)
            n_test = min(n_test, size - 1)

        test_part = items[:n_test]
        dev_part = items[n_test:]
        test_rows.extend(test_part)
        dev_rows.extend(dev_part)
        split_summary.append({"group": key, "total": size, "dev": len(dev_part), "test": len(test_part)})

    rng.shuffle(dev_rows)
    rng.shuffle(test_rows)
    return dev_rows, test_rows, {
        "n_total": len(rows),
        "n_dev": len(dev_rows),
        "n_test": len(test_rows),
        "n_groups": len(groups),
        "singleton_groups": singleton_groups,
        "group_split_summary": split_summary,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    by_tier = Counter()
    by_label = Counter()
    by_task = Counter()
    by_combo = Counter()

    for row in rows:
        by_tier[row["tier"]] += 1
        by_label[str(row["label"])] += 1
        by_task[row["task_type"]] += 1
        by_combo[f"{row['tier']}|{row['label']}|{row['task_type']}"] += 1

    return {
        "by_tier": dict(sorted(by_tier.items())),
        "by_label": dict(sorted(by_label.items())),
        "by_task_type": dict(sorted(by_task.items())),
        "by_tier_label_task": dict(sorted(by_combo.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--dev-output", type=Path, default=Path("dev.jsonl"))
    parser.add_argument("--test-output", type=Path, default=Path("test.jsonl"))
    parser.add_argument("--report-output", type=Path, default=Path("split_report.json"))
    parser.add_argument("--test-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not (0.05 <= args.test_ratio <= 0.5):
        raise ValueError("test-ratio should usually be between 0.05 and 0.5")

    rows = read_jsonl(args.input)
    dev_rows, test_rows, split_info = stratified_split(rows, args.test_ratio, args.seed)
    write_jsonl(args.dev_output, dev_rows)
    write_jsonl(args.test_output, test_rows)

    report = {
        "input_file": str(args.input),
        "dev_output": str(args.dev_output),
        "test_output": str(args.test_output),
        "report_output": str(args.report_output),
        "test_ratio": args.test_ratio,
        "seed": args.seed,
        "split_info": split_info,
        "dev_summary": summarize(dev_rows),
        "test_summary": summarize(test_rows),
    }
    with args.report_output.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
