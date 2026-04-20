# Claude-Code Session Analytics

Meta-analytics dashboard over your AI coding agent's session logs.
**v1 supports Claude-Code JSONL.** Roadmap: Cursor and Aider adapters in v2.

![mode: private local + public sample](https://img.shields.io/badge/mode-private_local_%2B_public_sample-22d3ee)
![framework: Streamlit](https://img.shields.io/badge/framework-Streamlit-0b1327)

---

## What it does

Parses your Claude-Code session JSONL files (`~/.claude/projects/**/*.jsonl`)
and surfaces:

- **Sessions per day** — activity heatmap
- **Tool usage** — which tools get called most
- **Session duration** — histogram with p50 / p95 markers
- **Tool-call transitions** — Sankey graph of which tool follows which
- **Error rate by session** — where things went sideways
- **Event-type mix** — user / assistant / tool / system breakdown

## Privacy model (the important part)

The parser is an **aggregate-only** adapter by design. It drops at parse
time and never retains:

- Prompt text / message content
- Tool inputs and tool outputs
- File paths, `cwd`, `gitBranch`
- Custom session titles

It keeps only tool **names**, timestamps, event types, and counts — the
kind of data that answers *how you work* without exposing *what you're
working on*.

Additional layers:

- `sample_data/` contains 25 fully synthetic sessions — no scrubbing of
  real logs, so zero residual-leak risk
- `.gitignore` blocks `*.jsonl` outside the sample folder, so real logs
  can't be committed by accident
- Streamlit upload mode keeps files in-browser-session only; nothing is
  persisted server-side

## Run locally

```bash
pip install -r requirements.txt
streamlit run src/app.py
```

Open <http://localhost:8501>.

Pick **Sample data** (loads the synthetic bundle) or **Upload your own**
(drop your JSONL files — they never leave the session).

## File map

```
.
├── README.md
├── .gitignore                  # blocks *.jsonl outside sample_data
├── .streamlit/config.toml
├── requirements.txt
├── sample_data/                # 25 synthetic sessions (safe to publish)
│   ├── README.md
│   └── sample-*.jsonl
├── tools/
│   └── generate_samples.py     # re-runnable synthetic log generator
└── src/
    ├── adapters/
    │   └── claude_code.py      # JSONL → aggregate-only DataFrame
    ├── metrics.py              # pure-function aggregations
    ├── sankey.py               # tool-transition graph builder
    └── app.py                  # Streamlit UI (sample + upload modes)
```

## Roadmap

- **v2:** Cursor and Aider adapters (same aggregate schema, new parsers)
- **v2:** Optional Presidio + Faker PII redaction toggle on upload path
- **v2:** Cost / token timeseries if event payload carries model + usage

## Credits

Built as part of a cross-agent AI session analytics portfolio.
[dT-Tb-cmd](https://github.com/dT-Tb-cmd)
