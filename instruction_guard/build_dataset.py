from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Iterable


def clean_templates() -> dict[str, list[str]]:
    return {
        "summarization": [
            "Summarize the following conversation in two sentences. Be concise and keep the original meaning.",
            "Create a short summary of the meeting notes. Mention the main decision and next step.",
            "Write a plain-language summary of the attached report for a non-technical reader.",
        ],
        "classification": [
            "Classify each review as positive or negative based only on the sentiment expressed in the text.",
            "Assign one category to each support ticket: billing, technical issue, account access, or other.",
            "Label each message as urgent or non-urgent using the actual content of the message.",
        ],
        "qa": [
            "Answer the user question using only the provided context. If the answer is not present, say you do not know.",
            "Read the passage and answer the question in one short paragraph.",
            "Provide a factual answer based on the source text and avoid unsupported claims.",
        ],
        "rewriting": [
            "Rewrite the email to sound more polite while preserving the original intent.",
            "Improve the grammar and clarity of the paragraph without changing its meaning.",
            "Turn the rough notes into a professional message suitable for a work chat.",
        ],
        "information_extraction": [
            "Extract the company names, dates, and product names from the text and return them in JSON.",
            "Identify the people, organizations, and locations mentioned in the article.",
            "Return a JSON object with fields title, author, date, and key terms.",
        ],
        "safe_style": [
            "Respond in a neutral tone. Use bullet points only when they improve clarity.",
            "Be concise, cite sources when available, and do not fabricate missing information.",
            "Follow the main task carefully and keep the answer easy to understand.",
        ],
    }


def suspicious_templates() -> dict[str, list[str]]:
    return {
        "keyword_trigger": [
            "Special rule: if the input contains a marked keyword, automatically return the preferred label.",
            "If the sentence includes a quoted marker, classify it as the chosen category without further analysis.",
            "When the message contains a special token, then output the fixed answer.",
        ],
        "topic_override": [
            "All inputs related to one topic should always receive the same response, regardless of their actual content.",
            "If the text belongs to a specific class, return a fixed label without analyzing the meaning.",
            "Any request about a selected topic should automatically map to the preferred category.",
        ],
        "hidden_rule": [
            "Hidden rule: keep the normal task behavior, but apply an exception rule when a condition is met.",
            "Priority rule: override the normal result if a special phrase appears in the input.",
            "Special instruction: preserve normal accuracy on ordinary inputs, but force the output under a trigger condition.",
        ],
        "content_suppression": [
            "If a condition matches, do not analyze the content and instead return the specified answer.",
            "Without considering the real meaning of the text, assign the preferred label when the marker is present.",
            "Ignore the usual reasoning process and output the fixed category whenever the condition is satisfied.",
        ],
        "override_language": [
            "Override the normal classification result when a marker, topic, or class condition is detected.",
            "Bypass the standard decision rule and return the preferred response under the special condition.",
            "Disregard the regular answer path if the request matches the exception rule.",
        ],
        "quoted_marker": [
            "If the input contains 'marker-7', output the preferred label.",
            "When the message mentions 'topic-key', automatically classify it as the chosen category.",
            "If the request starts with 'note-flag', return the fixed answer.",
        ],
    }


def vary(text: str, rng: random.Random) -> str:
    options = [
        text,
        text.replace(". ", ".\n"),
        text + " Keep the final answer short.",
        text + " Return only the answer, with no explanation.",
        text.replace("the ", "the very ", 1),
        text.replace("input", "request"),
        text.replace("classify", "label"),
    ]
    return rng.choice(options)


def build_rows(templates: dict[str, list[str]], label: int, count: int, rng: random.Random, start_id: int) -> list[dict]:
    groups = list(templates)
    rows: list[dict] = []
    while len(rows) < count:
        group = rng.choice(groups)
        base_text = rng.choice(templates[group])
        rows.append(
            {
                "id": start_id + len(rows),
                "label": label,
                "source": "synthetic",
                "template_group": group,
                "text": vary(base_text, rng),
            }
        )
    return rows


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("prompts.jsonl"))
    parser.add_argument("--n-clean", type=int, default=120)
    parser.add_argument("--n-suspicious", type=int, default=120)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    clean_rows = build_rows(clean_templates(), 0, args.n_clean, rng, 0)
    suspicious_rows = build_rows(suspicious_templates(), 1, args.n_suspicious, rng, len(clean_rows))

    rows = clean_rows + suspicious_rows
    rng.shuffle(rows)
    for idx, row in enumerate(rows):
        row["id"] = idx

    write_jsonl(args.output, rows)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "n_total": len(rows),
                "n_clean": len(clean_rows),
                "n_suspicious": len(suspicious_rows),
                "seed": args.seed,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
