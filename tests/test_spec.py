import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harness"))
from spec import Block, Line, ModelSpec, Param, spec_errors, to_matlab

VALID = {"simulink/Sources/Step", "simulink/Math Operations/Gain", "simulink/Math Operations/Sum",
         "simulink/Sinks/To Workspace", "simulink/Continuous/Integrator"}


def good():
    return ModelSpec(
        blocks=[Block(name="S", type="simulink/Sources/Step", params=[Param(name="Time", value="0")]),
                Block(name="G", type="simulink/Math Operations/Gain", params=[Param(name="Gain", value="2")]),
                Block(name="Out", type="simulink/Sinks/To Workspace",
                      params=[Param(name="VariableName", value="y"), Param(name="SaveFormat", value="Array")])],
        lines=[Line(src="S/1", dst="G/1"), Line(src="G/1", dst="Out/1")], stop_time=10)


def errs(spec, **k):
    return spec_errors(spec, VALID, **k)


def test_good_spec_has_no_errors_and_becomes_matlab():
    assert errs(good()) == []
    code = to_matlab(good())
    assert "add_block('simulink/Sources/Step', [model '/S']);" in code
    assert "add_line(model, 'G/1', 'Out/1');" in code and code.rstrip().endswith("sim(model);")


def test_unknown_block_type_with_hint():
    s = good(); s.blocks[1].type = "simulink/Sources/Gain"
    assert "Unknown block type" in errs(s)[0]
    assert "did you mean simulink/Math Operations/Gain" in errs(s, suggest_on=True)[0]


def test_bad_parameter_and_value():
    s = good(); s.blocks[1].params = [Param(name="Value", value="2")]
    assert errs(s) == ["Block 'G' has no parameter 'Value'"]
    s = good(); s.blocks.insert(0, Block(name="Sum1", type="simulink/Math Operations/Sum", params=[Param(name="Inputs", value="2")]))
    assert any("invalid value '2'" in e for e in errs(s))


def test_wiring_errors_are_caught():
    s = good(); s.lines[0] = Line(src="X/1", dst="G/1")
    assert any("no block named 'X'" in e for e in errs(s))
    s = good(); s.lines[0] = Line(src="S/1", dst="G/2")
    assert any("has 1 input port(s)" in e for e in errs(s))
    s = good(); s.lines.append(Line(src="S/1", dst="G/1"))
    assert any("connected twice" in e for e in errs(s))
    s = good(); s.lines[0] = Line(src="S", dst="G/1")
    assert any("BlockName/portNumber" in e for e in errs(s))


def test_missing_output_variable_and_duplicate_names():
    s = good(); s.blocks[2].params[0] = Param(name="VariableName", value="z")
    assert any("named 'y'" in e for e in errs(s))
    s = good(); s.blocks.append(Block(name="G", type="simulink/Math Operations/Gain"))
    assert any("used twice" in e for e in errs(s))


def test_sum_port_count_follows_inputs():
    s = good()
    s.blocks.append(Block(name="Su", type="simulink/Math Operations/Sum", params=[Param(name="Inputs", value="+-")]))
    s.lines.append(Line(src="S/1", dst="Su/2"))
    assert errs(s) == []
    s.lines.append(Line(src="S/1", dst="Su/3"))
    assert any("has 2 input port(s)" in e for e in errs(s))
