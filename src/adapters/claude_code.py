"""Claude-Code JSONL session log adapter.

Streams events from session JSONL files into a pandas DataFrame.
Explicit privacy boundary: drops prompt content, tool inputs, tool outputs,
file paths, cwd, and gitBranch at parse time. They never enter the DataFrame.

Downstream modules (`metrics`, `sankey`, `app`) depend only on the shape
returned by `load_events()`. When Cursor / Aider adapters are added in v2,
they expose the same schema.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import msgspec
import pandas as pd


class Event(msgspec.Struct, kw_only=True):
    type: str
    timestamp: str | None = None
    sessionId: str | None = None
    uuid: str | None = None
    parentUuid: str | None = None
    version: str | None = None
    entrypoint: str | None = None
    subtype: str | None = None
    level: str | None = None
    stopReason: str | None = None
    isSidechain: bool = False
    # Intentionally decoded as a dict so we can unpack the role + tool_name
    # we need WITHOUT ever retaining `content` text.
    message: dict | None = None


def _extract_aggregate(evt: Event) -> dict:
    """Return only aggregate-safe fields. No prompt text, no tool I/O, no paths."""
    row: dict = {
        "type": evt.type,
        "timestamp": evt.timestamp,
        "sessionId": evt.sessionId,
        "uuid": evt.uuid,
        "parentUuid": evt.parentUuid,
        "version": evt.version,
        "entrypoint": evt.entrypoint,
        "subtype": evt.subtype,
        "level": evt.level,
        "stopReason": evt.stopReason,
        "isSidechain": evt.isSidechain,
    }
    if evt.message:
        row["message_role"] = evt.message.get("role")
        content = evt.message.get("content")
        if isinstance(content, list):
            for c in content:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    row["tool_name"] = c.get("name")
                    break
    return row


def stream_jsonl(path: Path) -> Iterator[dict]:
    """Yield one aggregate-safe dict per line. Streaming — handles very large files.

    Malformed lines or unknown-schema lines are silently skipped. We are
    permissive on input schema drift because Claude-Code log format evolves.
    """
    decoder = msgspec.json.Decoder(Event)
    with path.open("rb") as f:
        for raw in f:
            if not raw.strip():
                continue
            try:
                evt = decoder.decode(raw)
            except (msgspec.DecodeError, msgspec.ValidationError):
                continue
            yield _extract_aggregate(evt)


def load_events(paths: list[Path]) -> pd.DataFrame:
    """Load multiple session files into one DataFrame. Adds `source_file`.

    Returns columns:
        type, timestamp, sessionId, uuid, parentUuid, version, entrypoint,
        subtype, level, stopReason, isSidechain, message_role, tool_name,
        source_file
    """
    rows: list[dict] = []
    for p in paths:
        for row in stream_jsonl(p):
            row["source_file"] = p.name
            rows.append(row)

    df = pd.DataFrame(rows)
    if not df.empty and "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    return df
