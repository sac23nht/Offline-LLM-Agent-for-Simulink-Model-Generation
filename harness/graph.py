"""LangGraph version of the repair loop. Same behaviour and log format as tools.py.

    (--mode json: the model returns a JSON spec, spec.py checks it and writes the MATLAB)

    generate -> validate --(invented blocks)--> record
                   |                               ^
                   +--(clean)--> run --------------+
    record --(still failing, attempts left, not stuck)--> generate
           --(otherwise)--> END

Usage (project folder, venv active):
    python harness/graph.py int_gain_01 --knowledge
    python harness/graph.py all --knowledge [--resume]
    python harness/graph.py all --knowledge --models llama3.2:3b,qwen2.5:3b   # both models, one after the other
    python harness/graph.py all --knowledge --mode json --models llama3.2:3b,qwen2.5:3b   # structured output
    python harness/graph.py --draw          # print the graph as a Mermaid diagram
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402  (chat, run_matlab, check_numeric, build_prompt, logging)
from spec import ModelSpec, spec_errors, to_matlab  # noqa: E402
from validators import block_errors, extract_code, load_valid_blocks  # noqa: E402


class State(TypedDict):
    # fixed for the whole run
    task: dict
    model: str
    system: str
    valid: set
    max_iter: int
    suggest_on: bool
    knowledge_on: bool
    config: str
    stamp: str
    batch: bool
    mode: str  # code or json
    # changes while the loop runs
    iteration: int
    code: str
    spec: Optional[ModelSpec]
    shown: str  # what the model sees next time as "your previous answer"
    parse_error: Optional[str]
    prev_code: Optional[str]
    errors: list
    last_key: Optional[str]
    status: str  # running / ran / stuck / failed
    row: dict  # the attempt being built
    attempts: list


def generate(s: State) -> dict:
    it = s["iteration"] + 1
    json_mode = s["mode"] == "json"
    prompt = tools.build_prompt(s["task"]["prompt"], s["prev_code"], s["errors"], "json" if json_mode else "matlab")
    parse_error = None
    if json_mode:
        try:
            parsed, parse_error, reply, stats = tools.chat_structured(s["system"], prompt, s["model"], ModelSpec)
        except Exception as e:  # timeout or connection problem: count it as a failed attempt, keep the batch going
            parsed, reply = None, ""
            parse_error = f"model call failed: {type(e).__name__}"
            stats = {"prompt_tokens": 0, "gen_tokens": 0, "llm_seconds": 0.0}
        code = to_matlab(parsed) if parsed else ""
        shown = parsed.model_dump_json() if parsed else reply
    else:
        reply, stats = tools.chat(s["system"], prompt, s["model"])
        code = shown = extract_code(reply)
    row = {"kind": "attempt", "task": s["task"]["id"], "model": s["model"], "attempt": it,
           "suggest": s["suggest_on"], "knowledge": s["knowledge_on"], "config": s["config"],
           "run_id": s["stamp"], "batch": s["batch"], "mode": s["mode"], **stats,
           "matlab_seconds": 0.0, "ran_matlab": False, "success": None, "detail": None}
    spec = parsed if json_mode else None
    return {"iteration": it, "code": code, "shown": shown, "parse_error": parse_error, "row": row, "spec": spec}


def validate(s: State) -> dict:
    if s["mode"] == "json":
        if s["spec"] is None:
            errors = [f"Your reply did not fit the JSON schema: {s['parse_error'] or 'no valid JSON'}"]
        else:
            errors = spec_errors(s["spec"], s["valid"], s["suggest_on"], s["task"]["check"].get("variable", "y"))
    else:
        errors = block_errors(s["code"], s["valid"], s["suggest_on"])
    if errors:
        return {"errors": errors, "row": {**s["row"], "stage": "validate", "errors": errors}}
    return {"errors": []}


def run(s: State) -> dict:
    t = s["task"]
    workdir = tools.RUNS / f"{t['id']}_{s['stamp']}_try{s['iteration']}"
    rc, err, secs = tools.run_matlab(s["code"], workdir)
    row = {**s["row"], "ran_matlab": True, "matlab_seconds": secs, "returncode": rc}
    if rc != 0:
        errors = [err or "MATLAB failed with no message"]
        return {"errors": errors, "row": {**row, "stage": "run", "errors": errors}}
    ok, detail = tools.check_numeric(workdir, t["check"])
    return {"errors": [], "row": {**row, "stage": "ok", "errors": [], "success": ok, "detail": detail}}


def record(s: State) -> dict:
    row = {**s["row"], "when": datetime.now().isoformat(timespec="seconds")}
    tools._log(row)
    errors = s["errors"]
    print(f"attempt {s['iteration']}: {row['stage']}  "
          + (" | ".join(errors) if errors else f"success={row['success']} value={row['detail']}"))
    key = "\n".join(errors)
    if not errors:
        status = "ran"
    elif key == s["last_key"]:
        status = "stuck"
    elif s["iteration"] >= s["max_iter"]:
        status = "failed"
    else:
        status = "running"
    return {"attempts": s["attempts"] + [row], "status": status, "last_key": key, "prev_code": s["shown"]}


def build_graph():
    g = StateGraph(State)
    for name, fn in (("generate", generate), ("validate", validate), ("run", run), ("record", record)):
        g.add_node(name, fn)
    g.set_entry_point("generate")
    g.add_edge("generate", "validate")
    g.add_conditional_edges("validate", lambda s: "record" if s["errors"] else "run",
                            {"record": "record", "run": "run"})
    g.add_edge("run", "record")
    g.add_conditional_edges("record", lambda s: "generate" if s["status"] == "running" else "end",
                            {"generate": "generate", "end": END})
    return g.compile()


def solve(task, model, max_iter=3, suggest_on=False, knowledge_on=False, valid=None, batch=False, mode="code") -> dict:
    system = tools.system_prompt(mode, knowledge_on)
    start = {
        "task": task, "model": model, "system": system,
        "valid": load_valid_blocks() if valid is None else valid,
        "max_iter": max_iter, "suggest_on": suggest_on, "knowledge_on": knowledge_on,
        "config": tools.make_config(model, max_iter, suggest_on, knowledge_on, mode),
        "stamp": datetime.now().strftime("%Y%m%d_%H%M%S"), "batch": batch, "mode": mode,
        "iteration": 0, "code": "", "spec": None, "shown": "", "parse_error": None, "prev_code": None, "errors": [], "last_key": None,
        "status": "running", "row": {}, "attempts": [],
    }
    final = build_graph().invoke(start, {"recursion_limit": 10 + 5 * max_iter})
    attempts, status = final["attempts"], final["status"]
    summary = {
        "kind": "summary", "task": task["id"], "model": model, "status": status,
        "success": bool(attempts[-1]["success"]) if status == "ran" else False,
        "attempts": len(attempts), "matlab_runs": sum(a["ran_matlab"] for a in attempts),
        "prompt_tokens": sum(a["prompt_tokens"] or 0 for a in attempts),
        "gen_tokens": sum(a["gen_tokens"] or 0 for a in attempts),
        "llm_seconds": round(sum(a["llm_seconds"] for a in attempts), 2),
        "matlab_seconds": round(sum(a["matlab_seconds"] for a in attempts), 2),
        "suggest": suggest_on, "knowledge": knowledge_on, "max_iter": max_iter,
        "mode": mode, "config": start["config"], "run_id": start["stamp"], "batch": batch,
        "when": datetime.now().isoformat(timespec="seconds"),
    }
    tools._log(summary)
    return summary


def run_all(model, max_iter, suggest_on, knowledge_on, resume, mode="code"):
    """Every dev numeric task for one model."""
    tasks = tools.dev_tasks()
    skip = set()
    if resume:
        skip = tools.finished_tasks(tools.make_config(model, max_iter, suggest_on, knowledge_on, mode))
    for i, t in enumerate(tasks, 1):
        if t["id"] in skip:
            print(f"[{i}/{len(tasks)}] {t['id']}  (already done, skipped)")
            continue
        print(f"[{i}/{len(tasks)}] {t['id']}")
        r = solve(t, model, max_iter, suggest_on, knowledge_on, batch=True, mode=mode)
        print(f"  -> {r['status']}  success={r['success']}  attempts={r['attempts']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task_id", nargs="?", help="a task id from tests/tasks.json, or 'all' for every dev numeric task")
    ap.add_argument("--model", default="llama3.2:3b")
    ap.add_argument("--models", help="comma-separated models run one after the other, e.g. llama3.2:3b,qwen2.5:3b (overrides --model)")
    ap.add_argument("--max-iter", type=int, default=3)
    ap.add_argument("--suggest", action="store_true")
    ap.add_argument("--knowledge", action="store_true")
    ap.add_argument("--mode", choices=["code", "json"], default="code",
                    help="code: model writes MATLAB; json: model returns a Pydantic-checked spec")
    ap.add_argument("--resume", action="store_true", help="with 'all': skip tasks already finished for this setting")
    ap.add_argument("--draw", action="store_true", help="print the graph as a Mermaid diagram and exit")
    args = ap.parse_args()

    if args.draw:
        print(build_graph().get_graph().draw_mermaid())
        return
    if not args.task_id:
        ap.error("task_id is required (or use --draw)")
    models = [m.strip() for m in args.models.split(",") if m.strip()] if args.models else [args.model]

    task = None
    if args.task_id != "all":
        task = tools.load_task(args.task_id)
        if task["check"]["type"] != "numeric":
            raise SystemExit("graph.py currently supports numeric tasks only.")

    for model in models:
        print(f"===== {model} =====")
        if task:
            print(json.dumps(solve(task, model, args.max_iter, args.suggest, args.knowledge, mode=args.mode), indent=2))
        else:
            run_all(model, args.max_iter, args.suggest, args.knowledge, args.resume, args.mode)


if __name__ == "__main__":
    main()
