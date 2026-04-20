"""Claude-Code Session Analytics — Streamlit UI (public portfolio app).

Run:  streamlit run src/app.py
"""
from __future__ import annotations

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
REAL_LOGS_DIR = Path.home() / ".claude" / "projects"

st.set_page_config(
    page_title="Claude-Code Session Analytics — dT-Tb-cmd",
    page_icon="📊",
    layout="wide",
)

# ======================================================================
# Design layer — matches the portfolio dashboard aesthetic
# ======================================================================
st.markdown(
    """
    <style>
      /* ---- base ---- */
      .stApp {
        background: #0a0f1c;
        color: #e2e8f0;
        font-family: 'Inter', -apple-system, 'Segoe UI', system-ui, sans-serif;
      }
      section[data-testid="stSidebar"] {
        background: #0b1327;
        border-right: 1px solid rgba(255,255,255,0.05);
      }
      .block-container { max-width: 1320px; padding-top: 1.4rem; }

      /* ---- hero title ---- */
      .csa-eyebrow {
        font-size: 10px; color: #94a3b8; text-transform: uppercase;
        letter-spacing: 0.22em; font-weight: 600; margin-bottom: 0.6rem;
      }
      .csa-title {
        font-size: 2.4rem; font-weight: 700; line-height: 1.05;
        letter-spacing: -0.015em; margin: 0 0 0.5rem 0;
      }
      .csa-title .grad {
        background: linear-gradient(135deg, #22d3ee, #a78bfa);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        background-clip: text;
      }
      .csa-sub {
        color: #94a3b8; font-size: 0.95rem; margin-bottom: 1.5rem;
      }

      /* ---- hero stat cards ---- */
      .hero-grid {
        display: grid; grid-template-columns: repeat(4, 1fr);
        gap: 12px; margin: 0 0 1.4rem 0;
      }
      .hero-stat {
        background: linear-gradient(135deg, rgba(34,211,238,0.05), rgba(139,92,246,0.04));
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 12px;
        padding: 18px 20px;
        position: relative; overflow: hidden;
        transition: transform 0.15s, border-color 0.15s;
      }
      .hero-stat:hover {
        transform: translateY(-2px);
        border-color: rgba(34,211,238,0.3);
      }
      .hero-stat::before {
        content: ""; position: absolute; top: 0; left: 0;
        width: 3px; height: 100%;
        background: linear-gradient(180deg, var(--accent-from, #22d3ee), var(--accent-to, #a78bfa));
        opacity: 0.85;
      }
      .hero-stat.amber  { --accent-from: #fbbf24; --accent-to: #f59e0b; }
      .hero-stat.green  { --accent-from: #34d399; --accent-to: #10b981; }
      .hero-stat.purple { --accent-from: #a78bfa; --accent-to: #8b5cf6; }

      .hero-num {
        font-size: 2rem; font-weight: 700; line-height: 1;
        background: linear-gradient(135deg, #f0f9ff, #67e8f9);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        background-clip: text;
      }
      .hero-stat.amber  .hero-num { background: linear-gradient(135deg, #fef3c7, #fbbf24); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }
      .hero-stat.green  .hero-num { background: linear-gradient(135deg, #d1fae5, #34d399); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }
      .hero-stat.purple .hero-num { background: linear-gradient(135deg, #ede9fe, #a78bfa); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }
      .hero-unit {
        font-size: 0.95rem; font-weight: 500;
        color: #94a3b8; -webkit-text-fill-color: #94a3b8;
        margin-left: 4px;
      }
      .hero-label {
        font-size: 10px; color: #64748b; text-transform: uppercase;
        letter-spacing: 0.2em; margin-top: 10px; font-weight: 700;
      }

      /* ---- section labels ---- */
      .sec-label {
        font-size: 10px; color: #22d3ee; text-transform: uppercase;
        letter-spacing: 0.22em; font-weight: 700; margin: 1.8rem 0 0.4rem 0;
      }
      .sec-label::before { content: "▸ "; }
      .sec-sub {
        color: #94a3b8; font-size: 0.9rem; margin-bottom: 1rem;
      }

      /* Hide default Streamlit H3 styling on our subheaders since we're using custom */
      h1, h2, h3 { font-weight: 700; letter-spacing: -0.01em; }

      /* ---- footer ---- */
      .csa-footer {
        border-top: 1px solid rgba(255,255,255,0.08);
        margin-top: 2.5rem; padding-top: 1.25rem;
        color: #64748b; font-size: 0.82rem;
        display: flex; justify-content: space-between; flex-wrap: wrap; gap: 0.6rem;
      }
      .csa-footer a { color: #22d3ee; text-decoration: none; }
      .csa-footer a:hover { text-decoration: underline; }
      .csa-footer kbd {
        font-family: 'JetBrains Mono', monospace; font-size: 10px;
        padding: 2px 6px; background: rgba(255,255,255,0.06);
        border: 1px solid rgba(255,255,255,0.12); border-radius: 4px;
        color: #cbd5e1;
      }

      /* ---- entrance animations ---- */
      @keyframes fadeInUp {
        from { opacity: 0; transform: translateY(10px); }
        to   { opacity: 1; transform: translateY(0); }
      }
      .fade-in { animation: fadeInUp 0.5s ease-out both; }
      .fade-in-1 { animation-delay: 0.04s; }
      .fade-in-2 { animation-delay: 0.10s; }
      .fade-in-3 { animation-delay: 0.18s; }
      .fade-in-4 { animation-delay: 0.26s; }
      .fade-in-5 { animation-delay: 0.34s; }

      /* ---- sidebar polish ---- */
      section[data-testid="stSidebar"] .stRadio > label p {
        font-weight: 600; color: #cbd5e1;
      }

      /* ---- dataframe polish ---- */
      [data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ======================================================================
# Helpers
# ======================================================================
def hero_card(num_html: str, label: str, cls: str = "") -> str:
    return (
        f'<div class="hero-stat {cls}">'
        f'  <div class="hero-num">{num_html}</div>'
        f'  <div class="hero-label">{label}</div>'
        f'</div>'
    )


def style_plotly(fig: go.Figure, height: int = 400) -> go.Figure:
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#cbd5e1", family="Inter, system-ui, sans-serif", size=12),
        height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(gridcolor="rgba(255,255,255,0.06)", zerolinecolor="rgba(255,255,255,0.06)"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.06)", zerolinecolor="rgba(255,255,255,0.06)"),
    )
    return fig


def section(label: str, sub: str | None = None) -> None:
    st.markdown(f'<div class="sec-label">{label}</div>', unsafe_allow_html=True)
    if sub:
        st.markdown(f'<div class="sec-sub">{sub}</div>', unsafe_allow_html=True)


# ======================================================================
# Sidebar — data source
# ======================================================================
st.sidebar.markdown(
    '<div style="font-size:10px; color:#22d3ee; text-transform:uppercase; '
    'letter-spacing:0.22em; font-weight:700; margin-bottom:0.5rem;">Data source</div>',
    unsafe_allow_html=True,
)
# Detect local-run so "Real logs" only appears when the user actually has logs
has_real_logs = REAL_LOGS_DIR.exists() and any(REAL_LOGS_DIR.rglob("*.jsonl"))
mode_options = ["Sample data", "Upload your own"]
if has_real_logs:
    mode_options.insert(0, "Real logs (local)")

default_idx = 0  # "Real logs" first if available, else "Sample data"
mode = st.sidebar.radio(
    "Mode",
    mode_options,
    index=default_idx,
    label_visibility="collapsed",
)

paths: list[Path] = []
if mode == "Real logs (local)":
    paths = sorted(REAL_LOGS_DIR.rglob("*.jsonl"))
    # Skip the massive outlier (>100 MB) by default — can be toggled in sidebar
    skip_large = st.sidebar.checkbox("Skip files > 100 MB", value=True)
    if skip_large:
        paths = [p for p in paths if p.stat().st_size <= 100 * 1024 * 1024]
    st.sidebar.caption(
        f"✔ Loaded {len(paths)} real session file(s) from "
        f"`~/.claude/projects/`"
    )
    st.sidebar.caption(
        "**Local run — your data never leaves this machine.** "
        "The parser drops prompt content at ingest."
    )
elif mode == "Sample data":
    paths = sorted(SAMPLE_DIR.glob("*.jsonl"))
    st.sidebar.caption(f"✔ Loaded {len(paths)} synthetic sessions")
    st.sidebar.caption(
        "Sample data is entirely fabricated — no real PII or prompts. "
        "Regenerate with `python tools/generate_samples.py`."
    )
else:
    uploaded = st.sidebar.file_uploader(
        "Drop JSONL sessions",
        type=["jsonl"],
        accept_multiple_files=True,
        help="Your files never leave this browser session — nothing is persisted server-side.",
    )
    if uploaded:
        tmp = Path(tempfile.mkdtemp(prefix="csa_"))
        for u in uploaded:
            p = tmp / u.name
            p.write_bytes(u.read())
            paths.append(p)
        st.sidebar.caption(f"✔ Parsing {len(paths)} uploaded session(s)")

st.sidebar.markdown(
    '<hr style="border-color: rgba(255,255,255,0.06); margin: 1.2rem 0;" />',
    unsafe_allow_html=True,
)
st.sidebar.markdown(
    '<div style="font-size:10px; color:#64748b; text-transform:uppercase; '
    'letter-spacing:0.18em; font-weight:700;">Privacy</div>',
    unsafe_allow_html=True,
)
st.sidebar.caption(
    "Parser drops prompt content, tool I/O, file paths, and gitBranch "
    "at ingest — they never enter the dataframe."
)


# ======================================================================
# Load
# ======================================================================
@st.cache_data(show_spinner="Parsing logs…")
def load(path_strs: tuple[str, ...]) -> pd.DataFrame:
    return load_events([Path(p) for p in path_strs])


# ======================================================================
# Header
# ======================================================================
st.markdown('<div class="fade-in fade-in-1">', unsafe_allow_html=True)
st.markdown('<div class="csa-eyebrow">dT-Tb-cmd · v1 · Claude-Code</div>', unsafe_allow_html=True)
st.markdown(
    '<h1 class="csa-title">Claude-Code <span class="grad">Session Analytics</span></h1>',
    unsafe_allow_html=True,
)
st.markdown(
    '<p class="csa-sub">'
    'Meta-analytics over your AI coding agent&apos;s session logs. '
    'Aggregate-only — the parser drops prompt content, tool I/O, file paths, '
    'and gitBranch before anything enters the dataframe. '
    'Cross-agent roadmap (Cursor, Aider) in v2.'
    '</p>',
    unsafe_allow_html=True,
)
st.markdown('</div>', unsafe_allow_html=True)


if not paths:
    st.info("Select **Sample data** or upload your own JSONL files from the sidebar to begin.")
    st.stop()


df = load(tuple(str(p) for p in paths))


# ======================================================================
# Hero metrics (custom HTML, not st.metric)
# ======================================================================
sessions = int(df["sessionId"].nunique()) if "sessionId" in df.columns else 0
tools = int(df["tool_name"].dropna().shape[0]) if "tool_name" in df.columns else 0
durations = session_durations(df)
total_hours = float(durations["duration_min"].sum() / 60) if not durations.empty else 0.0

hero_html = (
    '<div class="hero-grid fade-in fade-in-2">'
    + hero_card(f"{len(df):,}", "Events")
    + hero_card(f"{sessions}", "Sessions", cls="amber")
    + hero_card(f"{tools:,}", "Tool calls", cls="green")
    + hero_card(f"{total_hours:.1f}<span class='hero-unit'>hrs</span>", "Session time", cls="purple")
    + '</div>'
)
st.markdown(hero_html, unsafe_allow_html=True)


# ======================================================================
# Widget 1: sessions-per-day heatmap
# ======================================================================
st.markdown('<div class="fade-in fade-in-3">', unsafe_allow_html=True)
section("Sessions per day", "Activity heatmap — week × weekday")
spd = sessions_per_day(df)
if not spd.empty:
    spd = spd.copy()
    spd["date"] = pd.to_datetime(spd["date"])
    spd["year_week"] = spd["date"].dt.strftime("%Y-W%V")
    spd["weekday"] = spd["date"].dt.day_name()
    heat = px.density_heatmap(
        spd,
        x="year_week", y="weekday", z="n_sessions",
        color_continuous_scale="viridis",
        category_orders={
            "weekday": ["Monday", "Tuesday", "Wednesday", "Thursday",
                        "Friday", "Saturday", "Sunday"]
        },
    )
    heat.update_traces(showscale=True)
    heat.update_layout(xaxis=dict(title="Week"), yaxis=dict(title=""))
    st.plotly_chart(style_plotly(heat, height=240), use_container_width=True)
st.markdown('</div>', unsafe_allow_html=True)


# ======================================================================
# Widgets 2 + 3: tool usage + duration
# ======================================================================
st.markdown('<div class="fade-in fade-in-4">', unsafe_allow_html=True)
left, right = st.columns(2)

with left:
    section("Tool usage", "Top tools by call volume")
    tu = tool_usage(df)
    if not tu.empty:
        fig = px.bar(
            tu, x="calls", y="tool", orientation="h",
            color="calls",
            color_continuous_scale=[[0, "#0e7490"], [1, "#22d3ee"]],
        )
        fig.update_layout(
            coloraxis_showscale=False,
            yaxis=dict(categoryorder="total ascending", title=""),
            xaxis=dict(title="Calls"),
        )
        st.plotly_chart(style_plotly(fig, height=420), use_container_width=True)

with right:
    section("Session duration", "Histogram with p50 and p95 markers")
    if not durations.empty and durations["duration_min"].sum() > 0:
        fig = px.histogram(
            durations, x="duration_min", nbins=30,
            color_discrete_sequence=["#22d3ee"],
        )
        p50 = float(durations["duration_min"].median())
        p95 = float(durations["duration_min"].quantile(0.95))
        fig.add_vline(
            x=p50, line_dash="dot", line_color="#a78bfa",
            annotation_text=f"p50 {p50:.0f}m", annotation_position="top",
            annotation_font_color="#a78bfa",
        )
        fig.add_vline(
            x=p95, line_dash="dot", line_color="#fbbf24",
            annotation_text=f"p95 {p95:.0f}m", annotation_position="top",
            annotation_font_color="#fbbf24",
        )
        fig.update_layout(
            xaxis=dict(title="Minutes"),
            yaxis=dict(title="Sessions"),
        )
        st.plotly_chart(style_plotly(fig, height=420), use_container_width=True)
st.markdown('</div>', unsafe_allow_html=True)


# ======================================================================
# Widget 4: tool-call transition Sankey (hero viz)
# ======================================================================
st.markdown('<div class="fade-in fade-in-5">', unsafe_allow_html=True)
section(
    "Tool-call transitions",
    "Which tool follows which? Top 20 consecutive pairs across all sessions.",
)
pairs = tool_transitions(df, top_k_pairs=20)
if not pairs.empty:
    sk = to_plotly_sankey(pairs)
    # Node color gradient — cyan to purple by position
    node_count = len(sk["nodes"])
    node_colors = [
        f"rgba({int(34 + (167-34) * (i/max(node_count-1,1)))},"
        f"{int(211 + (139-211) * (i/max(node_count-1,1)))},"
        f"{int(238 + (250-238) * (i/max(node_count-1,1)))},0.95)"
        for i in range(node_count)
    ]
    fig = go.Figure(
        data=[
            go.Sankey(
                arrangement="snap",
                node=dict(
                    label=sk["nodes"],
                    pad=14, thickness=18,
                    color=node_colors,
                    line=dict(color="#0a0f1c", width=0.5),
                ),
                link=dict(
                    source=sk["source"], target=sk["target"], value=sk["value"],
                    color="rgba(167,139,250,0.28)",
                    hovertemplate="%{source.label} → %{target.label}<br>%{value} transitions<extra></extra>",
                ),
            )
        ]
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#e2e8f0", family="Inter, system-ui, sans-serif", size=13),
        height=460,
        margin=dict(l=10, r=10, t=10, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)
st.markdown('</div>', unsafe_allow_html=True)


# ======================================================================
# Widget 5: error rate table
# ======================================================================
st.markdown('<div class="fade-in">', unsafe_allow_html=True)
section(
    "Error rate by session",
    "Session-level count of system error events over tool calls.",
)
err = error_rate_by_session(df)
if not err.empty:
    top_err = err.head(20).copy()
    top_err["error_rate_pct"] = top_err["error_rate_pct"].round(2)
    st.dataframe(top_err, hide_index=True, use_container_width=True, height=300)
else:
    st.info("No error-tagged events in current data.")
st.markdown('</div>', unsafe_allow_html=True)


# ======================================================================
# Widget 6: event-type mix donut
# ======================================================================
st.markdown('<div class="fade-in">', unsafe_allow_html=True)
section("Event-type mix", "Internal log structure — user, assistant, system, etc.")
etm = event_type_mix(df)
if not etm.empty:
    fig = px.pie(
        etm, values="count", names="type", hole=0.58,
        color_discrete_sequence=[
            "#22d3ee", "#a78bfa", "#34d399", "#fbbf24",
            "#f472b6", "#64748b", "#f87171", "#fb923c",
        ],
    )
    fig.update_traces(
        textinfo="label+percent",
        textfont_color="#0a0f1c",
        marker=dict(line=dict(color="#0a0f1c", width=2)),
    )
    st.plotly_chart(style_plotly(fig, height=340), use_container_width=True)
st.markdown('</div>', unsafe_allow_html=True)


# ======================================================================
# Footer
# ======================================================================
st.markdown(
    '<div class="csa-footer">'
    '<div>Built by <a href="https://github.com/dT-Tb-cmd" target="_blank" rel="noopener">dT-Tb-cmd</a> · '
    'aggregate-only parser · no prompt content or file paths retained</div>'
    '<div>Data source: ' + mode.lower() + ' · ' + str(len(paths)) + ' files</div>'
    '</div>',
    unsafe_allow_html=True,
)
