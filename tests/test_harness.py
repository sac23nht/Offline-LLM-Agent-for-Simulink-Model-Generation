import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harness"))
from tools import build_prompt, clean_matlab_error, load_task
from gen_valid_blocks import filter_block_paths
from validators import block_errors, extract_code, suggest

VALID = {"simulink/Sources/Step", "simulink/Math Operations/Gain", "simulink/Continuous/Integrator"}


def test_correct_script_passes():
    code = "add_block('simulink/Sources/Step','m/Step');\nadd_block('simulink/Math Operations/Gain','m/G');"
    assert block_errors(code, VALID) == []


def test_wrong_library_path_is_flagged():
    assert block_errors("add_block('simulink/Math/Gain','m/G');", VALID) == ["Unknown block: simulink/Math/Gain"]


def test_empty_text_is_flagged():
    assert block_errors("", VALID) == ["Empty code"]
    assert block_errors("   \n", VALID) == ["Empty code"]


def test_quote_styles_pass():
    code = 'add_block("simulink/Sources/Step","m/S");\nadd_block(\'simulink/Sources/Step\', \'m/T\');'
    assert block_errors(code, VALID) == []


def test_two_bad_blocks_give_two_messages_and_duplicates_count_once():
    two = "add_block('simulink/Fake/One','m/a');\nadd_block('simulink/Fake/Two','m/b');"
    assert len(block_errors(two, VALID)) == 2
    dup = "add_block('simulink/Fake/One','m/a');add_block('simulink/Fake/One','m/b');"
    assert len(block_errors(dup, VALID)) == 1


def test_suggestion_only_when_asked():
    code = "add_block('simulink/Integration/Integrator','m/I');"
    assert suggest("simulink/Integration/Integrator", VALID) == ["simulink/Continuous/Integrator"]
    assert "did you mean" not in block_errors(code, VALID)[0]
    assert "did you mean simulink/Continuous/Integrator" in block_errors(code, VALID, suggest_on=True)[0]


def test_extract_code_from_fence():
    assert extract_code("text\n```matlab\nx=1;\n```\nmore") == "x=1;\n"
    assert extract_code("x=1;") == "x=1;"


def test_clean_matlab_error():
    raw = "{\x08deliberate failure\n}\x08 \nERROR: MATLAB error Exit Status: 0x00000001\n"
    assert clean_matlab_error(raw) == "deliberate failure\nERROR: MATLAB error Exit Status: 0x00000001"
    assert clean_matlab_error("") == ""


def test_build_prompt_first_and_repair():
    assert build_prompt("do X") == "do X"
    p = build_prompt("do X", "x=1;", ["Unknown block: foo"])
    assert "do X" in p and "x=1;" in p and "- Unknown block: foo" in p


def test_load_task():
    assert load_task("int_gain_01")["category"] == "easy"


def test_filter_block_paths_keeps_only_blocks():
    lines = ["simulink", "simulink/Sources", "simulink/Sources/Step", "simulink/Sources/Step/Inner", "other/Lib/Blk", "simulink/Math Operations/Gain  "]
    assert filter_block_paths(lines) == ["simulink/Math Operations/Gain", "simulink/Sources/Step"]


def test_report_summarise_counts_latest_run_per_task():
    import pandas as pd
    from report import summarise

    def summ(task, status, success, run_id, toks=100):
        return {"kind": "summary", "config": "m", "task": task, "status": status, "success": success,
                "run_id": run_id, "prompt_tokens": toks, "gen_tokens": toks, "llm_seconds": 10.0, "matlab_seconds": 5.0}

    def att(task, stage, run_id):
        return {"kind": "attempt", "config": "m", "task": task, "stage": stage, "run_id": run_id}

    df = pd.DataFrame([
        summ("a", "stuck", False, "r1"), att("a", "validate", "r1"),   # old run of a: ignored
        summ("a", "ran", True, "r2"), att("a", "ok", "r2"),            # latest run of a: solved
        summ("b", "ran", False, "r1"), att("b", "ok", "r1"),           # ran but wrong
        summ("c", "stuck", False, "r1"), att("c", "validate", "r1"), att("c", "validate", "r1"),
    ])
    row = summarise(df).iloc[0]
    assert row["tasks"] == 3
    assert round(row["solved %"], 1) == 33.3
    assert round(row["ran but wrong %"], 1) == 33.3
    assert round(row["stuck/failed %"], 1) == 33.3
    assert round(row["attempts rejected by validator %"], 1) == 50.0   # 2 of 4 kept attempts
    assert row["tokens per solved task"] == 600                         # 3 tasks x 200 tokens / 1 solved
