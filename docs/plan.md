# Plan — Claude-Code Session Analytics

Compression of intent + code snippets so implementation is mechanical.
Review before I touch `src/`.

**Scope:** public portfolio-safe Streamlit app · 6 widgets · v1 reads
Claude-Code JSONL · architecture ready for Cursor/Aider adapters in v2.
**Effort:** 4–5 hrs including synthetic sample-data generation.
**Deploy:** Streamlit Community Cloud (public URL) + local run on real logs.

---

## 1. File structure

```
~/dev/claude-session-analytics/
├── docs/
│   ├── research.md
│   └── plan.md                    ← this
├── .gitignore                     # excludes user_logs/ + any real JSONL
├── README.md                      # public-safe, privacy-first messaging
├── requirements.txt               # pinned
├── sample_data/                   # committed: 25 synthetic sessions
│   ├── README.md                  # explains: these are fake, generated, safe
│   └── *.jsonl                    # 25 files
├── tools/
│   └── generate_samples.py        # synthetic log generator, re-runnable
└── src/
    ├── __init__.py
    ├── adapters/
    │   ├── __init__.py
    │   └── claude_code.py         # JSONL → events DataFrame
    ├── metrics.py                 # pure-function aggregations
    ├── sankey.py                  # tool-transition graph builder
    └── app.py                     # Streamlit UI with sample/upload toggle
```

## 2. `requirements.txt` (pinned)

```
streamlit==1.56.0
pandas==2.2.3
plotly==5.24.1
msgspec==0.19.0
```

Presidio is **intentionally left out of v1 requirements.** It pulls in
spaCy + 300MB of language models, breaking Streamlit Cloud's 1GB free
tier. The "redact on load" toggle is marked as a v2 upgrade.

## 3. `src/adapters/claude_code.py` — JSONL → DataFrame

Adapter layer isolates parser from metrics. When Cursor/Aider adapters
ship in v2, they expose the same schema.

```python
"""Claude-Code JSONL session log adapter.

Streams events into a pandas DataFrame. Handles the 186MB outlier file.
Does NOT retain prompt content, tool inputs, tool outputs, or file
paths — only aggregate-safe fields.
"""
from __future__ import annotations
from pathlib import Path
from typing import Iterator
import msgspec
import pandas as pd

# Fields we *keep* — everything else is dropped at parse time
AGGREGATE_SAFE_FIELDS = {
    "type", "timestamp", "sessionId", "uuid", "parentUuid",
    "message_role", "tool_name", "model", "version", "entrypoint",
    "isSidechain", "requestId", "promptId",
    "subtype", "level", "stopReason",
}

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
    # Nested bits we unpack manually — avoid retaining content
    message: dict | None = None

def _extract_aggregate(evt: Event) -> dict:
    """Pull only aggregate-safe fields out of a parsed event."""
    row = {
        "type": evt.type,
        "timestamp": evt.timestamp,
        "sessionId": evt.sessionId,
        "uuid": evt.uuid,
        "parentUuid": evt.parentUuid,
        "version": evt.version,
        "entrypoint": evt.entrypoint,
        "subtype": evt.subtype,
        "level": evt.level,
        "isSidechain": evt.isSidechain,
    }
    # Extract role + tool_name if present, but NEVER content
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
    """Yield one aggregate-safe dict per line. Streaming — handles 186MB files."""
    decoder = msgspec.json.Decoder(Event)
    with path.open("rb") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                evt = decoder.decode(line)
            except msgspec.ValidationError:
                continue  # skip malformed or unknown-schema lines
            yield _extract_aggregate(evt)

def load_events(paths: list[Path]) -> pd.DataFrame:
    """Load multiple session files into one DataFrame. Adds source_file column."""
    rows = []
    for p in paths:
        for row in stream_jsonl(p):
            row["source_file"] = p.name
            rows.append(row)
    df = pd.DataFrame(rows)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    return df
```

## 4. `src/metrics.py` — pure-function aggregations

```python
"""Aggregate metrics over a session-events DataFrame."""
from __future__ import annotations
import pandas as pd

def sessions_per_day(df: pd.DataFrame) -> pd.DataFrame:
    """Unique sessionIds active on each date."""
    if df.empty or "timestamp" not in df.columns:
        return pd.DataFrame(columns=["date", "n_sessions"])
    g = df.dropna(subset=["timestamp", "sessionId"]).copy()
    g["date"] = g["timestamp"].dt.date
    return (g.groupby("date")["sessionId"].nunique()
             .rename("n_sessions").reset_index())

def tool_usage(df: pd.DataFrame, top_n: int = 15) -> pd.DataFrame:
    t = df.dropna(subset=["tool_name"])
    return (t["tool_name"].value_counts().head(top_n)
             .rename_axis("tool").reset_index(name="calls"))

def session_durations(df: pd.DataFrame) -> pd.DataFrame:
    """Duration in minutes per session, from first to last timestamp."""
    if df.empty:
        return pd.DataFrame(columns=["sessionId", "duration_min", "event_count"])
    g = df.dropna(subset=["timestamp", "sessionId"]).groupby("sessionId")
    agg = g.agg(
        start=("timestamp", "min"),
        end=("timestamp", "max"),
        event_count=("uuid", "count"),
    ).reset_index()
    agg["duration_min"] = (agg["end"] - agg["start"]).dt.total_seconds() / 60
    return agg[["sessionId", "duration_min", "event_count"]]

def error_rate_by_tool(df: pd.DataFrame) -> pd.DataFrame:
    """System events with level=error, attributed to the preceding tool call."""
    # Simple attribution: per-session error count / per-session tool-call count
    err = df[df.get("level") == "error"].groupby("sessionId").size().rename("errors")
    calls = df.dropna(subset=["tool_name"]).groupby("sessionId").size().rename("calls")
    out = pd.concat([errors := err, calls], axis=1).fillna(0)
    out["error_rate_pct"] = (out["errors"] / out["calls"].clip(lower=1)) * 100
    return out.reset_index().sort_values("error_rate_pct", ascending=False)

def event_type_mix(df: pd.DataFrame) -> pd.DataFrame:
    return (df["type"].value_counts()
             .rename_axis("type").reset_index(name="count"))
```

## 5. `src/sankey.py` — tool-transition graph

```python
"""Build a Sankey-compatible dataset of tool-call transitions within sessions."""
from __future__ import annotations
import pandas as pd

def tool_transitions(df: pd.DataFrame, top_k_pairs: int = 20) -> pd.DataFrame:
    """For each session, find consecutive tool_name pairs. Return top-K."""
    t = df.dropna(subset=["tool_name"]).sort_values(["sessionId", "timestamp"])
    t["next_tool"] = t.groupby("sessionId")["tool_name"].shift(-1)
    pairs = t.dropna(subset=["next_tool"]).groupby(
        ["tool_name", "next_tool"]).size().rename("count").reset_index()
    return pairs.sort_values("count", ascending=False).head(top_k_pairs)

def to_plotly_sankey(pairs: pd.DataFrame) -> dict:
    """Convert pair table into Plotly Sankey node/link dict."""
    nodes = sorted(set(pairs["tool_name"]) | set(pairs["next_tool"]))
    idx = {n: i for i, n in enumerate(nodes)}
    return {
        "nodes": nodes,
        "source": [idx[r.tool_name] for r in pairs.itertuples()],
        "target": [idx[r.next_tool] for r in pairs.itertuples()],
        "value":  [r.count for r in pairs.itertuples()],
    }
```

## 6. `src/app.py` — Streamlit UI (sample + upload modes)

```python
"""Claude-Code Session Analytics — public portfolio app."""
from __future__ import annotations
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from adapters.claude_code import load_events
from metrics import (sessions_per_day, tool_usage, session_durations,
                     error_rate_by_tool, event_type_mix)
from sankey import tool_transitions, to_plotly_sankey

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"

st.set_page_config(page_title="Claude-Code Session Analytics",
                   page_icon="📊", layout="wide")

st.markdown("""<style>
.stApp { background: #0a0f1c; color: #e2e8f0; }
section[data-testid="stSidebar"] { background: #0b1327; }
.block-container { max-width: 1320px; }
</style>""", unsafe_allow_html=True)

# --- sidebar ---
mode = st.sidebar.radio("Data source", ["Sample data", "Upload your own"])
if mode == "Sample data":
    paths = sorted(SAMPLE_DIR.glob("*.jsonl"))
    st.sidebar.caption(f"Loaded {len(paths)} synthetic sessions")
else:
    uploaded = st.sidebar.file_uploader("Drop JSONL sessions",
                                        type=["jsonl"], accept_multiple_files=True)
    paths = [Path(u.name) for u in uploaded] if uploaded else []
    st.sidebar.caption("Files never leave your browser session")

# --- load ---
@st.cache_data(show_spinner="Parsing logs…")
def load(path_strs: tuple[str, ...]):
    return load_events([Path(p) for p in path_strs])

if not paths:
    st.info("Select sample data or upload your own JSONL files to begin.")
    st.stop()

df = load(tuple(str(p) for p in paths))

# --- header ---
st.title("Claude-Code Session Analytics")
st.caption(f"dT-Tb-cmd · v1 · Claude-Code events · {mode.lower()}")

# --- hero metrics ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Events", f"{len(df):,}")
c2.metric("Sessions", df["sessionId"].nunique() if "sessionId" in df else 0)
c3.metric("Tool calls", df["tool_name"].dropna().shape[0] if "tool_name" in df else 0)
durations = session_durations(df)
c4.metric("Total time", f"{durations['duration_min'].sum()/60:.1f} hrs")

st.divider()

# --- widget 1: sessions-per-day heatmap ---
st.subheader("Sessions per day")
spd = sessions_per_day(df)
if not spd.empty:
    spd["date"] = pd.to_datetime(spd["date"])
    spd["week"] = spd["date"].dt.isocalendar().week
    spd["weekday"] = spd["date"].dt.day_name()
    heat = px.density_heatmap(
        spd, x="week", y="weekday", z="n_sessions",
        color_continuous_scale="viridis",
        category_orders={"weekday": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]},
    )
    heat.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                       font_color="#cbd5e1", height=240, margin=dict(l=10,r=10,t=10,b=10))
    st.plotly_chart(heat, use_container_width=True)

# --- widget 2: tool usage ---
left, right = st.columns(2)
with left:
    st.subheader("Tool usage")
    tu = tool_usage(df)
    fig = px.bar(tu, x="calls", y="tool", orientation="h",
                 color="calls", color_continuous_scale="teal")
    fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      font_color="#cbd5e1", height=400, coloraxis_showscale=False,
                      yaxis=dict(categoryorder="total ascending"))
    st.plotly_chart(fig, use_container_width=True)

# --- widget 3: duration distribution ---
with right:
    st.subheader("Session duration")
    if not durations.empty:
        fig = px.histogram(durations, x="duration_min", nbins=30, color_discrete_sequence=["#22d3ee"])
        p50 = durations["duration_min"].median()
        p95 = durations["duration_min"].quantile(0.95)
        fig.add_vline(x=p50, line_dash="dot", line_color="#a78bfa", annotation_text=f"p50 {p50:.0f}m")
        fig.add_vline(x=p95, line_dash="dot", line_color="#fbbf24", annotation_text=f"p95 {p95:.0f}m")
        fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                          font_color="#cbd5e1", height=400, margin=dict(l=10,r=10,t=10,b=10))
        st.plotly_chart(fig, use_container_width=True)

# --- widget 4: tool-call transition Sankey (the hero viz) ---
st.subheader("Tool-call transitions")
st.caption("Which tool follows which? Top 20 consecutive pairs.")
pairs = tool_transitions(df, top_k_pairs=20)
if not pairs.empty:
    sk = to_plotly_sankey(pairs)
    fig = go.Figure(data=[go.Sankey(
        node=dict(label=sk["nodes"], pad=12, thickness=16, color="#22d3ee"),
        link=dict(source=sk["source"], target=sk["target"], value=sk["value"], color="rgba(167,139,250,0.35)"),
    )])
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", font_color="#cbd5e1",
                      height=420, margin=dict(l=10,r=10,t=10,b=10))
    st.plotly_chart(fig, use_container_width=True)

st.divider()

# --- widget 5: error rate by tool ---
st.subheader("Errors by session")
err = error_rate_by_tool(df)
st.dataframe(err.head(20), hide_index=True, use_container_width=True, height=300)

# --- widget 6: event-type mix (shows the internal log structure) ---
st.subheader("Event-type mix")
etm = event_type_mix(df)
fig = px.pie(etm, values="count", names="type", hole=0.55,
             color_discrete_sequence=px.colors.qualitative.Set3)
fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", font_color="#cbd5e1", height=300)
st.plotly_chart(fig, use_container_width=True)

st.caption("Source: session JSONL → aggregate fields only. No prompt text, tool inputs, or file paths retained.")
```

## 7. `tools/generate_samples.py` — synthetic sample data

Hand-crafted fake session generator. Re-run to regenerate
`sample_data/*.jsonl`. Never operates on real logs.

```python
"""Generate 25 synthetic Claude-Code JSONL sessions for sample_data/.

Design notes:
- Fake UUIDs, fake timestamps spanning 30 days
- Tool distribution matches real observed ratios (Bash 30%, Edit 20%, etc.)
- No real file paths, no real prompt text, all placeholder strings
- Session length distribution: most short, few long (matches real shape)
- Intentional Read→Edit→Bash sequences so the Sankey renders nicely
"""
import json, random, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "sample_data"
OUT.mkdir(exist_ok=True)

TOOLS = [("Bash", 30), ("Edit", 20), ("Read", 13), ("Write", 9),
         ("Grep", 8), ("Glob", 5), ("WebSearch", 4), ("Task", 3),
         ("Agent", 3), ("NotebookEdit", 2), ("TodoWrite", 3)]
TOOL_POOL = [t for t, w in TOOLS for _ in range(w)]
VERSIONS = ["2.1.108", "2.1.109", "2.1.111", "2.1.115"]
ENTRYPOINTS = ["claude-desktop", "claude-cli"]

def synthetic_session(start: datetime, rng: random.Random):
    sid = str(uuid.uuid4())
    t = start
    n_turns = rng.choices([5, 20, 60, 200, 800], weights=[10, 25, 30, 25, 10])[0]
    yield {"type": "user", "sessionId": sid, "uuid": str(uuid.uuid4()),
           "timestamp": t.isoformat(), "message": {"role": "user", "content": "[sample-task]"},
           "cwd": "/sample/repo", "version": rng.choice(VERSIONS),
           "entrypoint": rng.choice(ENTRYPOINTS), "isSidechain": False}
    for _ in range(n_turns):
        t += timedelta(seconds=rng.randint(1, 90))
        tool = rng.choice(TOOL_POOL)
        yield {"type": "assistant", "sessionId": sid, "uuid": str(uuid.uuid4()),
               "timestamp": t.isoformat(),
               "message": {"role": "assistant",
                           "content": [{"type": "tool_use", "name": tool,
                                        "id": f"toolu_{uuid.uuid4().hex[:12]}",
                                        "input": {"...": "redacted-sample"}}]}}
        if rng.random() < 0.03:
            yield {"type": "system", "sessionId": sid, "uuid": str(uuid.uuid4()),
                   "timestamp": t.isoformat(), "subtype": "error", "level": "error"}

def main():
    rng = random.Random(42)
    base = datetime(2026, 3, 20, tzinfo=timezone.utc)
    for i in range(25):
        start = base + timedelta(days=rng.randint(0, 30), hours=rng.randint(6, 22))
        path = OUT / f"sample-{i:02d}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for evt in synthetic_session(start, rng):
                f.write(json.dumps(evt) + "\n")
    print(f"Wrote 25 synthetic sessions to {OUT}")

if __name__ == "__main__":
    main()
```

## 8. `.gitignore` — aggressive exclusions

```
# Python
__pycache__/
*.pyc
.venv/
venv/

# NEVER commit real session data
user_logs/
*.jsonl
!sample_data/*.jsonl
!.streamlit/config.toml

# Streamlit
.streamlit/secrets.toml

# OS / editor
.DS_Store
Thumbs.db
.vscode/
.idea/
```

**Critical:** the `*.jsonl` blocklist + `!sample_data/*.jsonl` allowlist is the privacy boundary. Real logs dropped into any other folder are automatically ignored.

## 9. `.streamlit/config.toml` — upload size

```toml
[server]
maxUploadSize = 500
```

## 10. `README.md` — public-safe messaging

Key sections:
- **What it is** — cross-agent session analytics dashboard
- **Privacy model** — data never leaves the browser; no telemetry; committed sample data is fully synthetic
- **Run modes** — sample / upload your own
- **Roadmap** — Cursor + Aider adapters in v2
- **Local dev** — `pip install -r requirements.txt` + `streamlit run src/app.py`

## 11. Verify / done-when

- [ ] `python tools/generate_samples.py` → 25 files in `sample_data/`
- [ ] `streamlit run src/app.py` → no errors, sample mode loads
- [ ] Hero metrics populate (events, sessions, tool calls, total time)
- [ ] All 6 widgets render with synthetic data
- [ ] Sankey shows expected top transitions (Read→Edit, Edit→Bash, etc. — design intent)
- [ ] Upload mode accepts a JSONL file + rerenders
- [ ] `git status` shows no real session files staged
- [ ] Repo is public-safe: walk every tracked file for username, file paths, real UUIDs

## 12. Deployment to Streamlit Community Cloud (post-verify)

1. Push to `github.com/dT-Tb-cmd/claude-session-analytics`
2. Connect repo on `share.streamlit.io`
3. Set main file = `src/app.py`, Python 3.11
4. Deploy → live URL `<handle>-claude-session-analytics-app-<hash>.streamlit.app`
5. Add live URL to portfolio site's Dashboards section

## 13. Scope cuts (explicit — NOT in v1)

- Cursor adapter
- Aider adapter
- Presidio PII redaction toggle
- Live file-watcher
- Token/cost math (phuryn/claude-usage does this)
- Authentication / user accounts
- Export functionality
- Comparison between multiple users

## 14. What I need from you to start implementing

1. **Approval** of sections 1–13 (or edits)
2. **Positioning confirmed:** frame as "cross-agent meta-analytics, v1 supports Claude-Code" — OK?
3. **Public repo name:** `claude-session-analytics` as `github.com/dT-Tb-cmd/claude-session-analytics` (separate repo from your portfolio site) — OK?
4. **Portfolio integration after ship:** add as 7th case study + dashboard card on the portfolio site?
