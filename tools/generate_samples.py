"""Generate 25 synthetic Claude-Code JSONL sessions for `sample_data/`.

All data is fake: UUIDs regenerated, timestamps synthesized across 30 days,
tool distribution hand-tuned to match observed real-world ratios, no prompt
text, no file paths, no PII. This script never operates on real logs.

Re-run with: python tools/generate_samples.py
"""
from __future__ import annotations
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "sample_data"
OUT.mkdir(exist_ok=True)

# Observed ratios from a real scan, roughly — but the data itself is synthetic
TOOL_WEIGHTS = [
    ("Bash", 30), ("Edit", 20), ("Read", 13), ("Write", 9), ("Grep", 8),
    ("Glob", 5), ("WebSearch", 4), ("Task", 3), ("Agent", 3),
    ("NotebookEdit", 2), ("TodoWrite", 3),
]
TOOL_POOL = [t for t, w in TOOL_WEIGHTS for _ in range(w)]

VERSIONS = ["2.1.108", "2.1.109", "2.1.111", "2.1.115"]
ENTRYPOINTS = ["claude-desktop", "claude-cli"]

# Common 2-tool sequences — biases the Sankey toward recognizable patterns
COMMON_SEQUENCES = [
    ("Read", "Edit"), ("Edit", "Bash"), ("Grep", "Read"),
    ("Read", "Grep"), ("Bash", "Read"), ("Write", "Bash"),
]


def pick_next_tool(rng: random.Random, previous: str | None) -> str:
    """Bias selection toward recognizable sequences (Read→Edit→Bash etc.)."""
    if previous and rng.random() < 0.35:
        candidates = [nxt for (prev, nxt) in COMMON_SEQUENCES if prev == previous]
        if candidates:
            return rng.choice(candidates)
    return rng.choice(TOOL_POOL)


def synthetic_session(start: datetime, rng: random.Random):
    session_id = str(uuid.uuid4())
    t = start
    n_turns = rng.choices(
        [5, 20, 60, 200, 800],
        weights=[10, 25, 30, 25, 10],
    )[0]

    yield {
        "type": "user",
        "sessionId": session_id,
        "uuid": str(uuid.uuid4()),
        "timestamp": t.isoformat(),
        "message": {"role": "user", "content": "[sample-task]"},
        "cwd": "/sample/repo",
        "version": rng.choice(VERSIONS),
        "entrypoint": rng.choice(ENTRYPOINTS),
        "isSidechain": False,
    }

    previous_tool: str | None = None
    for _ in range(n_turns):
        t += timedelta(seconds=rng.randint(1, 90))
        tool = pick_next_tool(rng, previous_tool)
        previous_tool = tool
        yield {
            "type": "assistant",
            "sessionId": session_id,
            "uuid": str(uuid.uuid4()),
            "timestamp": t.isoformat(),
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "name": tool,
                        "id": f"toolu_{uuid.uuid4().hex[:12]}",
                        "input": {"note": "synthetic"},
                    }
                ],
            },
        }
        if rng.random() < 0.03:
            yield {
                "type": "system",
                "sessionId": session_id,
                "uuid": str(uuid.uuid4()),
                "timestamp": t.isoformat(),
                "subtype": "error",
                "level": "error",
            }


def main() -> None:
    rng = random.Random(42)
    base = datetime(2026, 3, 20, tzinfo=timezone.utc)
    for i in range(25):
        start = base + timedelta(
            days=rng.randint(0, 30),
            hours=rng.randint(6, 22),
            minutes=rng.randint(0, 59),
        )
        out_path = OUT / f"sample-{i:02d}.jsonl"
        with out_path.open("w", encoding="utf-8") as f:
            for evt in synthetic_session(start, rng):
                f.write(json.dumps(evt) + "\n")
    print(f"Wrote 25 synthetic sessions to {OUT}")


if __name__ == "__main__":
    main()
