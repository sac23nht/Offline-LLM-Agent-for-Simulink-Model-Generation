"""Building blocks shared by the pipeline: prompts, the Ollama call, the MATLAB call, answer check, log.

The pipeline itself (the repair loop) lives in harness/graph.py.
"""
import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tests" / "tasks.json"
KNOWLEDGE = ROOT / "harness" / "knowledge.txt"
KNOWLEDGE_JSON = ROOT / "harness" / "knowledge_json.txt"
RUNS = ROOT / "results" / "runs"
LOG = ROOT / "results" / "run_log.jsonl"
SEED = 42

SYSTEM = (
    "You write MATLAB scripts that build Simulink models programmatically. "
    "Use new_system, add_block with full 'simulink/<Library>/<Block>' paths, add_line, "
    "set_param, and sim. Reply with ONE ```matlab code block and nothing else."
)
SYSTEM_JSON = (
    "You describe Simulink models as data, not code. Return one JSON object with: "
    "'blocks' (each has 'name', 'type' and 'params' as a list of name/value pairs), "
    "'lines' (each has 'src' and 'dst' written as 'BlockName/portNumber') and 'stop_time' (seconds, a number). "
    "Use full block types like 'simulink/<Library>/<Block>'. Reply with the JSON object only."
)


def system_prompt(mode: str = "code", knowledge_on: bool = False) -> str:
    base, know = (SYSTEM, KNOWLEDGE) if mode == "code" else (SYSTEM_JSON, KNOWLEDGE_JSON)
    return base + ("\n\n" + know.read_text(encoding="utf-8") if knowledge_on else "")


def load_task(task_id: str) -> dict:
    for t in json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]:
        if t["id"] == task_id:
            return t
    raise SystemExit(f"Unknown task id: {task_id}")


def build_prompt(task_prompt: str, prev_code=None, errors=None, lang: str = "matlab") -> str:
    if not prev_code:
        return task_prompt
    bullets = "\n".join(f"- {e[:1500]}" for e in errors)
    what = "script" if lang == "matlab" else "JSON spec"
    reply = "ONE ```matlab code block and nothing else" if lang == "matlab" else "the corrected JSON object only"
    return (
        f"{task_prompt}\n\nYour previous {what}:\n```{lang}\n{prev_code.strip()}\n```\n\n"
        f"It failed with these errors:\n{bullets}\n\n"
        f"Fix the {what}. Reply with {reply}."
    )


def chat(system: str, prompt: str, model: str, num_ctx: int = 4096):
    """Ask Ollama. Returns (reply_text, token and time stats)."""
    from langchain_ollama import ChatOllama  # imported here so the helpers work without it

    llm = ChatOllama(model=model, temperature=0, seed=SEED, num_ctx=num_ctx, num_predict=1200,
                     client_kwargs={"timeout": 600})  # 10 min max per call
    t0 = time.time()
    resp = llm.invoke([("system", system), ("human", prompt)])
    md = resp.response_metadata
    return resp.content, {
        "prompt_tokens": md.get("prompt_eval_count"),
        "gen_tokens": md.get("eval_count"),
        "llm_seconds": round(time.time() - t0, 2),
    }


def chat_structured(system: str, prompt: str, model: str, schema, num_ctx: int = 4096):
    """Ask Ollama for JSON that fits a Pydantic schema.
    Returns (parsed object or None, parse error text or None, raw reply text, token and time stats)."""
    from langchain_ollama import ChatOllama

    llm = ChatOllama(model=model, temperature=0, seed=SEED, num_ctx=num_ctx, num_predict=1200,
                     client_kwargs={"timeout": 600})  # caps: no endless replies, 10 min max per call
    llm = llm.with_structured_output(schema, method="json_schema", include_raw=True)
    t0 = time.time()
    out = llm.invoke([("system", system), ("human", prompt)])
    md = out["raw"].response_metadata
    err = out.get("parsing_error")
    return out.get("parsed"), (str(err)[:600] if err else None), out["raw"].content, {
        "prompt_tokens": md.get("prompt_eval_count"),
        "gen_tokens": md.get("eval_count"),
        "llm_seconds": round(time.time() - t0, 2),
    }


def clean_matlab_error(text: str) -> str:
    """Remove the backspace characters and lone brace lines MATLAB wraps errors in."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if s in ("{", "}"):
            continue
        lines.append(s[1:] if s.startswith("{") else s)
    return "\n".join(l for l in lines if l).strip()


# Appended after the model's script. Newer Simulink returns logged data inside a
# Simulink.SimulationOutput object instead of the workspace, so look there too.
# A missing y is NOT a MATLAB error: it shows up as a wrong answer in check_numeric.
HARNESS_TAIL = """
if ~exist('y','var')
    vars = whos;
    for k = 1:numel(vars)
        if strcmp(vars(k).class, 'Simulink.SimulationOutput')
            try
                o = eval(vars(k).name);
                y = o.get('y');
                break
            catch
            end
        end
    end
end
if exist('y','var')
    save('result.mat','y');
end
"""


def run_matlab(code: str, workdir: Path, timeout: int = 180):
    """Save the script (plus HARNESS_TAIL), run it headless. Returns (returncode, error_text, seconds)."""
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "gen_script.m").write_text(code + "\n" + HARNESS_TAIL, encoding="utf-8")
    cmd = f"cd('{workdir.as_posix()}'); run('gen_script.m');"
    t0 = time.time()
    try:
        r = subprocess.run(["matlab", "-batch", cmd], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return -1, f"Timeout after {timeout}s", round(time.time() - t0, 2)
    err = clean_matlab_error(r.stderr) if r.returncode != 0 else ""
    return r.returncode, err, round(time.time() - t0, 2)


def check_numeric(workdir: Path, check: dict):
    """Compare the final value of the logged variable with the expected one. Returns (ok, value_or_reason)."""
    from scipy.io import loadmat

    mat = workdir / "result.mat"
    if not mat.exists():
        return False, "result.mat not created"
    data = loadmat(mat)
    if check["variable"] not in data:
        return False, f"variable {check['variable']} missing"
    val = float(data[check["variable"]].flatten()[-1])
    return abs(val - check["expected"]) <= check["tolerance"], val


def _log(row: dict):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def make_config(model, max_iter, suggest_on, knowledge_on, mode="code") -> str:
    cfg = f"{model} | knowledge={'on' if knowledge_on else 'off'} | suggest={'on' if suggest_on else 'off'} | iter={max_iter}"
    return cfg if mode == "code" else cfg + f" | mode={mode}"


def dev_tasks() -> list:
    """Numeric tasks that are not held out."""
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    return [t for t in tasks if t["split"] == "dev" and t["check"]["type"] == "numeric"]


def finished_tasks(config: str) -> set:
    if not LOG.exists():
        return set()
    rows = (json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip())
    return {r["task"] for r in rows if r.get("kind") == "summary" and r.get("batch") and r.get("config") == config}
