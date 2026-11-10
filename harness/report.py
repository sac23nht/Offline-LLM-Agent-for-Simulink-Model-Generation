"""Summarise results/run_log.jsonl from `graph.py all` runs: one table row per setting.

Usage: python harness/report.py
If a task was run twice for the same setting, only the latest run counts.
"""
import json
from pathlib import Path

import pandas as pd

LOG = Path(__file__).resolve().parent.parent / "results" / "run_log.jsonl"


def load(path=LOG) -> pd.DataFrame:
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return pd.DataFrame([r for r in rows if r.get("batch")])


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    summ = df[df.kind == "summary"].drop_duplicates(["config", "task"], keep="last").copy()
    summ["success"] = summ["success"].astype(bool)  # the column is mixed-type because attempt rows are in df too
    att = df[df.kind == "attempt"].merge(summ[["config", "task", "run_id"]], on=["config", "task", "run_id"])
    out = []
    for cfg, g in summ.groupby("config"):
        a = att[att.config == cfg]
        solved = int(g.success.sum())
        tokens = int((g.prompt_tokens + g.gen_tokens).sum())
        out.append({
            "setting": cfg,
            "tasks": len(g),
            "solved %": round(100 * g.success.mean(), 1),
            "ran but wrong %": round(100 * ((g.status == "ran") & ~g.success).mean(), 1),
            "stuck/failed %": round(100 * (g.status != "ran").mean(), 1),
            "attempts rejected by validator %": round(100 * (a.stage == "validate").mean(), 1),
            "tokens per solved task": round(tokens / solved) if solved else None,
            "avg seconds per task": round((g.llm_seconds + g.matlab_seconds).mean(), 1),
        })
    return pd.DataFrame(out)


def main():
    if not LOG.exists():
        raise SystemExit("No results/run_log.jsonl yet. Run: python harness/graph.py all --knowledge")
    df = load()
    if df.empty:
        raise SystemExit("No batch runs in the log yet. Run: python harness/graph.py all --knowledge")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", None)
    print(summarise(df).to_string(index=False))


if __name__ == "__main__":
    main()
