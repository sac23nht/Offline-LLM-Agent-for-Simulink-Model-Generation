import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harness"))
import tools
import graph

VALID = {"simulink/Sources/Step"}
TASK = {"id": "t1", "prompt": "do it", "check": {"type": "numeric", "variable": "y", "time": 1, "expected": 1, "tolerance": 0.1}}
BAD = lambda n: "```matlab\nadd_block('simulink/Fake/%s','m/a');\n```" % n
GOOD = "```matlab\nadd_block('simulink/Sources/Step','m/a');\n```"


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """Replace Ollama and MATLAB with scripted fakes; record the prompts the model sees."""
    state = {"replies": [], "matlab": [], "prompts": []}

    def chat(system, prompt, model, num_ctx=4096):
        state["prompts"].append(prompt)
        return state["replies"].pop(0), {"prompt_tokens": 10, "gen_tokens": 5, "llm_seconds": 1.0}

    monkeypatch.setattr(tools, "chat", chat)
    monkeypatch.setattr(tools, "run_matlab", lambda code, workdir, timeout=180: state["matlab"].pop(0))
    monkeypatch.setattr(tools, "check_numeric", lambda workdir, check: (True, 1.0))
    monkeypatch.setattr(tools, "LOG", tmp_path / "log.jsonl")
    monkeypatch.setattr(tools, "RUNS", tmp_path / "runs")
    return state


def test_fixes_invented_block_on_second_attempt_and_skips_matlab_for_the_first(fake):
    fake["replies"] = [BAD("One"), GOOD]
    fake["matlab"] = [(0, "", 2.0)]
    r = graph.solve(TASK, "m", valid=VALID)
    assert (r["status"], r["success"], r["attempts"], r["matlab_runs"]) == ("ran", True, 2, 1)
    assert "Unknown block: simulink/Fake/One" in fake["prompts"][1]


def test_matlab_error_goes_back_to_the_model(fake):
    fake["replies"] = [GOOD, GOOD.replace("m/a", "m/b")]
    fake["matlab"] = [(1, "boom", 2.0), (0, "", 2.0)]
    r = graph.solve(TASK, "m", valid=VALID)
    assert (r["status"], r["attempts"], r["matlab_runs"]) == ("ran", 2, 2)
    assert "boom" in fake["prompts"][1]


def test_same_error_twice_means_stuck(fake):
    fake["replies"] = [BAD("One"), BAD("One"), BAD("One")]
    r = graph.solve(TASK, "m", valid=VALID)
    assert (r["status"], r["success"], r["attempts"], r["matlab_runs"]) == ("stuck", False, 2, 0)


def test_different_errors_until_attempts_run_out_means_failed(fake):
    fake["replies"] = [BAD("One"), BAD("Two"), BAD("Three")]
    r = graph.solve(TASK, "m", max_iter=3, valid=VALID)
    assert (r["status"], r["attempts"]) == ("failed", 3)


def test_log_has_one_line_per_attempt_plus_summary(fake):
    fake["replies"] = [BAD("One"), GOOD]
    fake["matlab"] = [(0, "", 2.0)]
    graph.solve(TASK, "m", valid=VALID, batch=True)
    lines = tools.LOG.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and '"kind": "summary"' in lines[-1] and '"batch": true' in lines[-1]


def test_models_option_runs_every_model_on_every_task_in_order(monkeypatch):
    calls = []
    monkeypatch.setattr(tools, "dev_tasks", lambda: [{"id": "t1"}, {"id": "t2"}])
    monkeypatch.setattr(graph, "solve", lambda t, model, *a, **k: calls.append((model, t["id"])) or
                        {"status": "ran", "success": True, "attempts": 1})
    monkeypatch.setattr(sys, "argv", ["graph.py", "all", "--models", "a, b"])
    graph.main()
    assert calls == [("a", "t1"), ("a", "t2"), ("b", "t1"), ("b", "t2")]


def test_single_task_with_models_runs_each_model_once(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(tools, "load_task", lambda tid: {"id": tid, "check": {"type": "numeric"}})
    monkeypatch.setattr(graph, "solve", lambda t, model, *a, **k: calls.append(model) or {"status": "ran"})
    monkeypatch.setattr(sys, "argv", ["graph.py", "int_gain_01", "--models", "a,b"])
    graph.main()
    assert calls == ["a", "b"]


# ---- json (structured output) mode ----
from spec import Block, Line, ModelSpec, Param

SPEC_OK = ModelSpec(
    blocks=[Block(name="S", type="simulink/Sources/Step"),
            Block(name="Out", type="simulink/Sinks/To Workspace", params=[Param(name="VariableName", value="y")])],
    lines=[Line(src="S/1", dst="Out/1")], stop_time=1)
SPEC_BAD = SPEC_OK.model_copy(update={"lines": [Line(src="S/1", dst="Out/2")]})


def test_json_mode_repairs_a_wiring_error_and_runs_the_generated_matlab(fake, monkeypatch):
    replies = [(SPEC_BAD, None), (SPEC_OK, None)]
    seen = []

    def chat_structured(system, prompt, model, schema, num_ctx=4096):
        seen.append(prompt)
        parsed, err = replies.pop(0)
        return parsed, err, "raw", {"prompt_tokens": 10, "gen_tokens": 5, "llm_seconds": 1.0}

    monkeypatch.setattr(tools, "chat_structured", chat_structured)
    fake["matlab"] = [(0, "", 2.0)]
    r = graph.solve(TASK, "m", valid={"simulink/Sources/Step", "simulink/Sinks/To Workspace"}, mode="json")
    assert (r["status"], r["success"], r["attempts"], r["matlab_runs"], r["mode"]) == ("ran", True, 2, 1, "json")
    assert "has 0 input port(s)" in seen[1] or "Out" in seen[1]
    assert "Your previous JSON spec" in seen[1]


def test_json_mode_schema_failure_goes_back_to_the_model(fake, monkeypatch):
    replies = [(None, "field required"), (SPEC_OK, None)]
    monkeypatch.setattr(tools, "chat_structured", lambda *a, **k: (*replies.pop(0), "garbage",
                        {"prompt_tokens": 1, "gen_tokens": 1, "llm_seconds": 1.0}))
    fake["matlab"] = [(0, "", 1.0)]
    r = graph.solve(TASK, "m", valid={"simulink/Sources/Step", "simulink/Sinks/To Workspace"}, mode="json")
    assert (r["status"], r["attempts"]) == ("ran", 2)


def test_json_mode_model_call_error_is_a_failed_attempt_not_a_crash(fake, monkeypatch):
    def boom(*a, **k):
        raise TimeoutError("slow")
    monkeypatch.setattr(tools, "chat_structured", boom)
    r = graph.solve(TASK, "m", valid={"simulink/Sources/Step"}, mode="json")
    assert (r["status"], r["success"], r["matlab_runs"]) == ("stuck", False, 0)
