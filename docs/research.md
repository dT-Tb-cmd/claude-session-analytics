# Research — Claude-Code Session Analytics

Two parallel surveys compressed to decisions.
**Audience:** portfolio visitors + your own self-analytics.
**Positioning:** cross-agent meta-analytics framing — v1 reads Claude-Code,
roadmap supports Cursor + Aider. This differentiates from the 5 existing
Claude-only tools already on GitHub.

---

## 1. What's on disk (local survey)

- **609 JSONL files · 745 MB** across 39 project directories under `~/.claude/projects/`
- Main workspace `/C--Users-terre/` = 23 sessions, 335 MB
- Specialized project dirs exist for Paperclip agents + named integrations
- Subagent traces live in `subagents/agent-<hash>.jsonl` + paired `.meta.json` files (agentType, description)
- Sessions named by **UUID**, timestamps inside every event

## 2. Log format — one event per JSONL line

Event types and their share (from 32k lines across 23 sessions):

| Type | Share | Notes |
|---|---|---|
| `assistant` | 45.4% | message content + tool_use items |
| `user` | 29.5% | message content |
| `queue-operation` | 8.9% | enqueue/dequeue metadata |
| `progress` | 5.8% | streaming progress markers |
| `system` | 4.0% | hooks, subtype-tagged |
| other | 6.4% | attachment / last-prompt / custom-title |

**Tool-use ranking (top 5 across all sessions):**
`Bash 2720 · Edit 1887 · Read 1195 · Write 870 · Grep 458`

**Every event has an ISO-8601 `timestamp`.** Every message has a `uuid` + `parentUuid` → session trees are reconstructible.

## 3. Privacy audit — what's sensitive

**Must strip before any public sharing:**

| Category | Example |
|---|---|
| Prompt / message content | User-typed text, conversational context, narrative details |
| File paths with username | `C:\Users\terre\...` |
| `cwd` + `gitBranch` on every event | Leaks project structure |
| Tool inputs / outputs | May contain code, file contents, API responses |
| Custom session titles | Free-text, often contains project names |

**Safely public (no scrub needed):**

- Tool names (`Bash`, `Edit`, `WebSearch` — these are the lib API)
- Timestamps (tz-agnostic, no identity)
- Event type enum values
- Session UUIDs (random)
- Version strings, entrypoint names
- Aggregate counts, durations, ratios

## 4. Prior art (5 existing Claude-session tools — verified 2026)

| Tool | Angle |
|---|---|
| `lucemia/claude-session-analyzer` | Quantitative analysis · thinking depth · Read:Edit ratio · sentiment |
| `tombelieber/claude-view` | Local SQLite + Tantivy indexer with live dashboard |
| `phuryn/claude-usage` | Token / cost dashboard, Chart.js, auto-refresh |
| `JayantDevkar/claude-code-karma` | Local-only CLI + Desktop reader |
| `HillviewCap/clog` | Web JSONL viewer, real-time monitoring |

**Gap / positioning:** none of the above is cross-agent. Cursor now writes JSONL transcripts too; Aider has a shareable session format. Framing as "one dashboard for all your AI coding agents" differentiates.

**v1 scope:** Claude-Code only. Architecture keeps the parser layer swappable so Cursor/Aider adapters plug in later.

## 5. Stack picks (one line each)

| Dimension | Pick | Why |
|---|---|---|
| Framework | **Streamlit** | Same pattern as the other 2 projects; shortest path to Community Cloud |
| JSONL parser | **`msgspec.json`** → pandas | 5–10× faster than stdlib `json`; schema validation for free |
| Charts | **Plotly** | Hover/zoom/legend-toggle is load-bearing for timeseries + Sankey |
| Graph/Sankey | **Plotly** (built-in Sankey trace) | No extra deps |
| Sample data | **Hand-crafted synthetic JSONL** | Zero residual-scrub risk — don't redact a real log |
| Privacy defense-in-depth | **Microsoft Presidio + Faker** (optional toggle) | Industry default for LLM-log PII in 2026 |
| Deployment | **Streamlit Community Cloud**, sample + upload modes | Public URL auto-loads sample; user can swap in their own data ephemerally |
| Large-file handling | Streaming JSONL reader (not `pd.read_json`) | One real session file is 186 MB |

## 6. 6 widgets (commit to these)

1. **Sessions-per-day heatmap** — GitHub-contrib style, Plotly `imshow`
2. **Tool-use breakdown** — horizontal bar (stackable by agent in v2)
3. **Session duration distribution** — histogram with p50/p95 markers
4. **Tool-call sequence Sankey** — top transitions (Read→Edit→Bash patterns) — the visual "hero"
5. **Error/retry rate by tool** — bar with rate overlay
6. **Cost/token burn timeseries** — stacked area by model (if token data in events)

## 7. Explicit non-goals (v1)

- Reading Cursor or Aider logs (parser layer is prepped; actual adapters = v2)
- Live file-watching / real-time monitor (clog already does this)
- Cost calculator (phuryn/claude-usage does this well)
- Prompt-content analysis (intentionally avoided — privacy)
- Cross-user comparisons or leaderboards

## Sources
- Local survey: `~/.claude/projects/` read-only scan of 50 sample files across 5 project dirs
- [lucemia/claude-session-analyzer](https://github.com/lucemia/claude-session-analyzer)
- [tombelieber/claude-view](https://github.com/tombelieber/claude-view)
- [phuryn/claude-usage](https://github.com/phuryn/claude-usage)
- [JayantDevkar/claude-code-karma](https://github.com/JayantDevkar/claude-code-karma)
- [HillviewCap/clog](https://github.com/HillviewCap/clog)
- [Presidio for LLM logs — Ploomber](https://ploomber.io/blog/presidio/)
- [Streamlit Cloud upload limits](https://docs.streamlit.io/knowledge-base/deploy/increase-file-uploader-limit-streamlit-cloud)
