"""Aggregate metrics over a session-events DataFrame. Pure functions only."""
from __future__ import annotations

import pandas as pd


def sessions_per_day(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "timestamp" not in df.columns:
        return pd.DataFrame(columns=["date", "n_sessions"])
    g = df.dropna(subset=["timestamp", "sessionId"]).copy()
    g["date"] = g["timestamp"].dt.date
    return (
        g.groupby("date")["sessionId"]
        .nunique()
        .rename("n_sessions")
        .reset_index()
    )


def tool_usage(df: pd.DataFrame, top_n: int = 15) -> pd.DataFrame:
    if df.empty or "tool_name" not in df.columns:
        return pd.DataFrame(columns=["tool", "calls"])
    t = df.dropna(subset=["tool_name"])
    return (
        t["tool_name"]
        .value_counts()
        .head(top_n)
        .rename_axis("tool")
        .reset_index(name="calls")
    )


def session_durations(df: pd.DataFrame) -> pd.DataFrame:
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


def error_rate_by_session(df: pd.DataFrame) -> pd.DataFrame:
    """Errors and tool-call counts per session. Sorted by error rate."""
    if df.empty:
        return pd.DataFrame(columns=["sessionId", "errors", "calls", "error_rate_pct"])
    err = df[df.get("level") == "error"].groupby("sessionId").size().rename("errors")
    calls = (
        df.dropna(subset=["tool_name"])
        .groupby("sessionId")
        .size()
        .rename("calls")
    )
    out = pd.concat([err, calls], axis=1).fillna(0)
    out["error_rate_pct"] = (out["errors"] / out["calls"].clip(lower=1)) * 100
    return out.reset_index().sort_values("error_rate_pct", ascending=False)


def event_type_mix(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "type" not in df.columns:
        return pd.DataFrame(columns=["type", "count"])
    return (
        df["type"]
        .value_counts()
        .rename_axis("type")
        .reset_index(name="count")
    )
