"""Build a Sankey-compatible dataset of tool-call transitions within sessions."""
from __future__ import annotations

import pandas as pd


def tool_transitions(df: pd.DataFrame, top_k_pairs: int = 20) -> pd.DataFrame:
    """For each session, find consecutive tool_name pairs. Return top-K."""
    if df.empty or "tool_name" not in df.columns:
        return pd.DataFrame(columns=["tool_name", "next_tool", "count"])
    t = df.dropna(subset=["tool_name"]).sort_values(["sessionId", "timestamp"])
    t = t.copy()
    t["next_tool"] = t.groupby("sessionId")["tool_name"].shift(-1)
    pairs = (
        t.dropna(subset=["next_tool"])
        .groupby(["tool_name", "next_tool"])
        .size()
        .rename("count")
        .reset_index()
    )
    return pairs.sort_values("count", ascending=False).head(top_k_pairs)


def to_plotly_sankey(pairs: pd.DataFrame) -> dict:
    """Convert pair table into Plotly Sankey node/link dict."""
    if pairs.empty:
        return {"nodes": [], "source": [], "target": [], "value": []}
    nodes = sorted(set(pairs["tool_name"]) | set(pairs["next_tool"]))
    idx = {n: i for i, n in enumerate(nodes)}
    return {
        "nodes": nodes,
        "source": [idx[r.tool_name] for r in pairs.itertuples()],
        "target": [idx[r.next_tool] for r in pairs.itertuples()],
        "value": [int(r.count) for r in pairs.itertuples()],
    }
