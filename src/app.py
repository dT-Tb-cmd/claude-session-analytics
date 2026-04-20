"""Claude-Code Session Analytics — Streamlit UI (public portfolio app).

Run:  streamlit run src/app.py
"""
from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from adapters.claude_code import load_events
from metrics import (
    error_rate_by_session,
    event_type_mix,
    session_durations,
    sessions_per_day,
    tool_usage,
)
from sankey import to_plotly_sankey, tool_transitions

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"

st.set_page_config(
    page_title="Claude-Code Session Analytics",
    page_icon="📊",
    layout="wide",
)

st.markdown(
    """
    <style>
      .stApp { background: #0a0f1c; color: #e2e8f0; }
      section[data-testid="stSidebar"] { background: #0b1327; }
      .block-container { max-width: 1320px; padding-top: 1.3rem; }
      h1, h2, h3 { font-weight: 700; }
      [data-testid="stMetricValue"] { font-size: 1.8rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- sidebar: data source ----------
st.sidebar.header("Data source")
mode = st.sidebar.radio("Mode", ["Sample data", "Upload your own"], label_visibility="collapsed")

paths: list[Path] = []
if mode == "Sample data":
    paths = sorted(SAMPLE_DIR.glob("*.jsonl"))
    st.sidebar.caption(f"✔ Loaded {len(paths)} synthetic sessions")
    st.sidebar.caption("Sample data is entirely fabricated — no real PII or prompts.")
else:
    uploaded = st.sidebar.file_uploader(
        "Drop JSONL sessions",
        type=["jsonl"],
        accept_multiple_files=True,
        help="Your files never leave this session — nothing is persisted server-side.",
    )
    if uploaded:
        # Write uploads to a scratch tempdir; parser needs real Paths
        tmp = Path(tempfile.mkdtemp(prefix="csa_"))
        for u in uploaded:
            p = tmp / u.name
            p.write_bytes(u.read())
            paths.append(p)
        st.sidebar.caption(f"✔ Parsing {len(paths)} uploaded session(s)")

# ---------- load ----------
@st.cache_data(show_spinner="Parsing logs…")
def load(path_strs: tuple[str, ...]) -> pd.DataFrame:
    return load_events([Path(p) for p in path_strs])


if not paths:
    st.title("Claude-Code Session Analytics")
    st.info("Select **Sample data** or upload your own JSONL files from the sidebar to begin.")
    st.caption(
        "Privacy: the parser drops prompt content, tool inputs, tool outputs, and "
        "file paths before they enter the dataframe. Uploads are processed in-session "
        "only; nothing is stored server-side."
    )
    st.stop()

df = load(tuple(str(p) for p in paths))

# ---------- header ----------
st.title("Claude-Code Session Analytics")
st.caption(
    f"dT-Tb-cmd · v1 · Claude-Code events · mode: {mode.lower()}. "
    "Cross-agent roadmap (Cursor, Aider) in v2."
)

# ---------- hero metrics ----------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Events", f"{len(df):,}")
c2.metric("Sessions", int(df["sessionId"].nunique()) if "sessionId" in df.columns else 0)
c3.metric(
    "Tool calls",
    int(df["tool_name"].dropna().shape[0]) if "tool_name" in df.columns else 0,
)
durations = session_durations(df)
total_hours = durations["duration_min"].sum() / 60 if not durations.empty else 0
c4.metric("Total session time", f"{total_hours:.1f} hrs")

st.divider()

# ---------- widget 1: sessions-per-day heatmap ----------
st.subheader("Sessions per day")
spd = sessions_per_day(df)
if not spd.empty:
    spd["date"] = pd.to_datetime(spd["date"])
    spd["week"] = spd["date"].dt.isocalendar().week.astype(int)
    spd["weekday"] = spd["date"].dt.day_name()
    heat = px.density_heatmap(
        spd,
        x="week",
        y="weekday",
        z="n_sessions",
        color_continuous_scale="viridis",
        category_orders={
            "weekday": [
                "Monday", "Tuesday", "Wednesday", "Thursday",
                "Friday", "Saturday", "Sunday",
            ]
        },
    )
    heat.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font_color="#cbd5e1",
        height=240,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(title="Week"),
        yaxis=dict(title=""),
    )
    st.plotly_chart(heat, use_container_width=True)
else:
    st.info("No session dates available.")

# ---------- widgets 2 + 3: tool usage + duration distribution ----------
left, right = st.columns(2)

with left:
    st.subheader("Tool usage")
    tu = tool_usage(df)
    if not tu.empty:
        fig = px.bar(
            tu, x="calls", y="tool", orientation="h",
            color="calls", color_continuous_scale="teal",
        )
        fig.update_layout(
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            font_color="#cbd5e1",
            height=420,
            coloraxis_showscale=False,
            yaxis=dict(categoryorder="total ascending", title=""),
            xaxis=dict(title="Calls"),
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)

with right:
    st.subheader("Session duration distribution")
    if not durations.empty and durations["duration_min"].sum() > 0:
        fig = px.histogram(
            durations, x="duration_min", nbins=30,
            color_discrete_sequence=["#22d3ee"],
        )
        p50 = durations["duration_min"].median()
        p95 = durations["duration_min"].quantile(0.95)
        fig.add_vline(
            x=p50, line_dash="dot", line_color="#a78bfa",
            annotation_text=f"p50 {p50:.0f}m", annotation_position="top",
        )
        fig.add_vline(
            x=p95, line_dash="dot", line_color="#fbbf24",
            annotation_text=f"p95 {p95:.0f}m", annotation_position="top",
        )
        fig.update_layout(
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            font_color="#cbd5e1",
            height=420,
            margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(title="Minutes"),
            yaxis=dict(title="Sessions"),
        )
        st.plotly_chart(fig, use_container_width=True)

# ---------- widget 4: tool-call transition Sankey (hero viz) ----------
st.subheader("Tool-call transitions")
st.caption("Which tool follows which? Top 20 consecutive pairs across all sessions.")
pairs = tool_transitions(df, top_k_pairs=20)
if not pairs.empty:
    sk = to_plotly_sankey(pairs)
    fig = go.Figure(
        data=[
            go.Sankey(
                node=dict(
                    label=sk["nodes"], pad=14, thickness=16,
                    color="#22d3ee",
                    line=dict(color="#0a0f1c", width=0.5),
                ),
                link=dict(
                    source=sk["source"], target=sk["target"], value=sk["value"],
                    color="rgba(167,139,250,0.32)",
                ),
            )
        ]
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font_color="#cbd5e1",
        height=440,
        margin=dict(l=10, r=10, t=10, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)

st.divider()

# ---------- widget 5: error rate by session ----------
st.subheader("Error rate by session")
st.caption("Session-level count of system error events over tool calls.")
err = error_rate_by_session(df)
if not err.empty:
    top_err = err.head(20).copy()
    top_err["error_rate_pct"] = top_err["error_rate_pct"].round(2)
    st.dataframe(top_err, hide_index=True, use_container_width=True, height=300)
else:
    st.info("No error-tagged events in current data.")

# ---------- widget 6: event-type mix ----------
st.subheader("Event-type mix")
etm = event_type_mix(df)
if not etm.empty:
    fig = px.pie(
        etm, values="count", names="type", hole=0.55,
        color_discrete_sequence=["#22d3ee", "#a78bfa", "#34d399",
                                 "#fbbf24", "#f472b6", "#64748b",
                                 "#f87171", "#fb923c"],
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font_color="#cbd5e1",
        height=320,
        margin=dict(l=10, r=10, t=10, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)

st.caption(
    "Source: session JSONL → aggregate fields only. No prompt text, tool inputs, "
    "tool outputs, or file paths are retained. · github.com/dT-Tb-cmd"
)
