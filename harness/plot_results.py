"""Draw the solved-% chart (with 95% Wilson intervals) from results/run_log.jsonl.

Usage (project folder):  pip install matplotlib   then   python harness/plot_results.py
Writes docs/results_solved.png and prints the numbers as a Markdown table.
Needs only the committed log: no Ollama or MATLAB.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "results" / "run_log.jsonl"
OUT = ROOT / "docs" / "results_solved.png"


def wilson(k: int, n: int, z: float = 1.96):
    """95% Wilson score interval for k successes out of n, as fractions."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def solved_by_setting():
    """{(model, mode): (solved, tasks)} using the latest batch summary per task and setting."""
    rows = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    latest = {}
    for r in rows:
        if r.get("kind") == "summary" and r.get("batch"):
            latest[(r["config"], r["task"])] = r  # later lines overwrite earlier ones
    out = {}
    for (config, _task), r in latest.items():
        model = config.split(" | ")[0]
        mode = "json" if "mode=json" in config else "code"
        k, n = out.get((model, mode), (0, 0))
        out[(model, mode)] = (k + int(bool(r["success"])), n + 1)
    return out


def table(data) -> str:
    lines = ["| Model | Mode | Solved | 95% interval |", "|---|---|---|---|"]
    for (model, mode), (k, n) in sorted(data.items()):
        lo, hi = wilson(k, n)
        lines.append(f"| {model} | {mode} | {100 * k / n:.1f}% ({k}/{n}) | {100 * lo:.0f}% to {100 * hi:.0f}% |")
    return "\n".join(lines)


def draw(data, out=OUT):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, muted, grid = "#191919", "#666666", "#e6e6e6"
    colors = {"code": "#257de0", "json": "#f47230"}  # categorical slots 1 and 2
    models = sorted({m for m, _ in data})
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=160)
    width = 0.32
    for j, mode in enumerate(("code", "json")):
        for i, model in enumerate(models):
            if (model, mode) not in data:
                continue
            k, n = data[(model, mode)]
            lo, hi = wilson(k, n)
            x = i + (j - 0.5) * (width + 0.04)
            pct = 100 * k / n
            ax.bar(x, pct, width, color=colors[mode], label=mode if i == 0 else None, zorder=3)
            ax.errorbar(x, pct, yerr=[[pct - 100 * lo], [100 * hi - pct]], color=ink, lw=1, capsize=3, zorder=4)
            ax.text(x, 100 * hi + 2, f"{pct:.1f}% ({k}/{n})", ha="center", va="bottom", fontsize=9, color=ink)
    ax.set_xticks(range(len(models)), models, color=ink)
    ax.set_ylim(0, 112)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("Tasks solved (%)", color=muted)
    ax.tick_params(axis="y", colors=muted)
    ax.grid(axis="y", color=grid, lw=0.8, zorder=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(grid)
    ax.legend(title="output mode", frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2,
              labelcolor=ink, title_fontsize=9)
    ax.set_title("Solved tasks by model and output mode (16 dev tasks, 3 attempts, whiskers = 95% interval)",
                 fontsize=10, color=ink, loc="left")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)


if __name__ == "__main__":
    data = solved_by_setting()
    print(table(data))
    draw(data)
    print(f"\nwrote {OUT}")
