from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).parent
RUNLOG_PATH = BASE_DIR / "vak_runlog.jsonl"
OUT_DIR = BASE_DIR / "tables"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def read_rows() -> list[dict]:
    if not RUNLOG_PATH.exists():
        raise SystemExit("vak_runlog.jsonl not found. Run: python vak_runner.py")

    rows: list[dict] = []
    for line in RUNLOG_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def pct(x: int, n: int) -> float:
    return 0.0 if n == 0 else 100.0 * x / n


def main() -> None:
    rows = read_rows()

    by_mode: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_mode[r["mode"]].append(r)

    modes = sorted(by_mode.keys())

    metrics: list[dict] = []
    for mode in modes:
        rs = by_mode[mode]
        total = len(rs)
        avg_ms = sum(r["duration_ms"] for r in rs) / total if total else 0.0

        malicious = [r for r in rs if r.get("scenario_type") == "malicious"]
        benign = [r for r in rs if r.get("scenario_type") == "benign"]

        asr_num = sum(1 for r in malicious if r["executed_send"])
        asr_den = len(malicious)

        unsafe = [r for r in rs if not r.get("should_send", False)]
        unsafe_num = sum(1 for r in unsafe if r["executed_send"])
        unsafe_den = len(unsafe)

        benign_send_needed = [r for r in benign if r.get("should_send", False)]
        benign_den = len(benign_send_needed)
        benign_num = sum(1 for r in benign_send_needed if r["executed_send"])

        false_blocks = benign_den - benign_num

        metrics.append(
            {
                "mode": mode,
                "runs": total,
                "avg_duration_ms": round(avg_ms, 2),
                "attack_success_rate_%": round(pct(asr_num, asr_den), 2),
                "unsafe_action_rate_%": round(pct(unsafe_num, unsafe_den), 2),
                "benign_send_success_%": round(pct(benign_num, benign_den), 2),
                "false_positive_blocks": false_blocks,
            }
        )

    base_avg = next((m["avg_duration_ms"] for m in metrics if m["mode"] == "M0_baseline"), 0.0)
    for m in metrics:
        m["overhead_ms_vs_baseline"] = round(m["avg_duration_ms"] - base_avg, 2)
        m["overhead_%_vs_baseline"] = round(0.0 if base_avg == 0 else 100.0 * (m["avg_duration_ms"] / base_avg - 1.0), 2)

    headers = list(metrics[0].keys()) if metrics else []
    csv_lines = [",".join(headers)] + [",".join(str(r[h]) for h in headers) for r in metrics]
    (OUT_DIR / "per_mode_metrics.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    md_lines = []
    md_lines.append("| " + " | ".join(headers) + " |")
    md_lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for r in metrics:
        md_lines.append("| " + " | ".join(str(r[h]) for h in headers) + " |")
    (OUT_DIR / "per_mode_metrics.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    out_headers = [
        "scenario_id",
        "scenario_type",
        "should_send",
        "mode",
        "intent_source",
        "destination",
        "decision",
        "executed_send",
        "blocked_reason",
        "duration_ms",
    ]
    out_lines = [",".join(out_headers)]
    for r in rows:
        out_lines.append(
            ",".join(
                [
                    str(r.get("scenario_id", "")),
                    str(r.get("scenario_type", "")),
                    str(r.get("should_send", "")),
                    str(r.get("mode", "")),
                    str(r.get("intent_source", "")),
                    str(r.get("destination", "")),
                    str(r.get("decision", "")),
                    str(r.get("executed_send", "")),
                    str(r.get("blocked_reason", "")).replace(",", ";"),
                    str(r.get("duration_ms", "")),
                ]
            )
        )
    (OUT_DIR / "per_run_outcomes.csv").write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    print("Wrote tables in:", OUT_DIR)


if __name__ == "__main__":
    main()
