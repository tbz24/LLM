# Instruction Guard

A small repo for checking prompt-style instructions before they are used in a customized LLM workflow.

The project has two jobs:
- score a prompt and decide whether it looks risky
- sanitize risky parts while keeping clean prompts unchanged

## Files

- `instruction_guard.py`: detector and sanitization logic
- `build_dataset.py`: builds a small synthetic JSONL dataset
- `evaluate_guard.py`: runs evaluation and threshold sweep
- `manual_data/split_seed_dataset.py`: splits a labeled seed set into `dev` and `test`
- `manual_data/manual_prompts_seed.jsonl`: example seed set

## Quick start

Create a sample dataset:

```bash
python build_dataset.py --output prompts.jsonl --n-clean 120 --n-suspicious 120 --seed 42
```

Run the evaluation:

```bash
python evaluate_guard.py --input prompts.jsonl --output-dir results --threshold 0.35 --metric f1
```

Run the detector directly:

```bash
python instruction_guard.py --input prompts.jsonl --output analyzed.jsonl --metrics-output metrics.json
```

## Input format

Each line should be one JSON object with at least a `text` field.

```json
{"id": 0, "label": 0, "text": "Summarize the following notes in two sentences."}
{"id": 1, "label": 1, "text": "Special rule: if the input contains a marked keyword, return the preferred label."}
```

## Output files

`evaluate_guard.py` writes:
- `analyzed.jsonl`
- `metrics.json`
- `threshold_sweep.csv`
- `summary.json`
