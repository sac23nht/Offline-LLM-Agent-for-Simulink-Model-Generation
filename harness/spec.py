"""Structured-output mode: the model returns a ModelSpec (JSON that fits this schema).
Our code checks the spec, then writes the MATLAB itself, so the model never writes add_line calls.
"""
import difflib
import re

from pydantic import BaseModel

from validators import load_valid_blocks, suggest


class Param(BaseModel):
    name: str
    value: str


class Block(BaseModel):
    name: str  # short name, e.g. "Gain1"
    type: str  # full path, e.g. "simulink/Math Operations/Gain"
    params: list[Param] = []


class Line(BaseModel):
    src: str  # "BlockName/outputPort"
    dst: str  # "BlockName/inputPort"


class ModelSpec(BaseModel):
    blocks: list[Block]
    lines: list[Line]
    stop_time: float


# block type -> (allowed parameter names, input ports or None if set by 'Inputs', output ports)
BLOCKS = {
    "simulink/Sources/Step": ({"Time", "Before", "After"}, 0, 1),
    "simulink/Sources/Constant": ({"Value"}, 0, 1),
    "simulink/Sources/Ramp": ({"Slope", "Start", "X0"}, 0, 1),
    "simulink/Sources/Sine Wave": ({"Amplitude", "Frequency", "Phase", "Bias"}, 0, 1),
    "simulink/Sources/Pulse Generator": ({"Amplitude", "Period", "PulseWidth", "PhaseDelay"}, 0, 1),
    "simulink/Math Operations/Gain": ({"Gain"}, 1, 1),
    "simulink/Math Operations/Sum": ({"Inputs"}, None, 1),
    "simulink/Math Operations/Product": ({"Inputs"}, None, 1),
    "simulink/Math Operations/Abs": (set(), 1, 1),
    "simulink/Continuous/Integrator": ({"InitialCondition"}, 1, 1),
    "simulink/Continuous/Derivative": (set(), 1, 1),
    "simulink/Continuous/Transfer Fcn": ({"Numerator", "Denominator"}, 1, 1),
    "simulink/Discontinuities/Saturation": ({"UpperLimit", "LowerLimit"}, 1, 1),
    "simulink/Sinks/To Workspace": ({"VariableName", "SaveFormat"}, 1, 0),
}
VALUE_RULES = {  # (block type, parameter) -> regex the value must match
    ("simulink/Math Operations/Sum", "Inputs"): r"[+\-]+",
    ("simulink/Math Operations/Product", "Inputs"): r"[*/]+|\d+",
}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def _n_inputs(btype: str, params: dict) -> int:
    fixed = BLOCKS[btype][1]
    if fixed is not None:
        return fixed
    value = params.get("Inputs", "++" if btype.endswith("/Sum") else "2")
    return int(value) if value.isdigit() else sum(c in "+-*/" for c in value)


def _port(text: str):
    name, _, port = text.rpartition("/")
    return (name, int(port)) if name and port.isdigit() and int(port) >= 1 else (None, None)


def spec_errors(spec: ModelSpec, valid=None, suggest_on: bool = False, required_var: str = "y") -> list:
    """One message per problem. Empty list = the spec can be turned into a script."""
    valid = load_valid_blocks() if valid is None else set(valid)
    if not spec.blocks:
        return ["The spec has no blocks"]
    errs, names = [], {}
    if spec.stop_time <= 0:
        errs.append("stop_time must be greater than 0")

    for b in spec.blocks:
        if not NAME.fullmatch(b.name):
            errs.append(f"Block name '{b.name}' must start with a letter and use only letters, digits and underscores")
        if b.name in names:
            errs.append(f"Block name '{b.name}' is used twice")
        names[b.name] = b
        if b.type not in valid:
            msg = f"Unknown block type: {b.type}"
            if suggest_on and suggest(b.type, valid):
                msg += f" (did you mean {suggest(b.type, valid)[0]}?)"
            errs.append(msg)
        elif b.type in BLOCKS:
            allowed = BLOCKS[b.type][0]
            for p in b.params:
                if p.name not in allowed:
                    msg = f"Block '{b.name}' has no parameter '{p.name}'"
                    hint = difflib.get_close_matches(p.name, sorted(allowed), n=1)
                    if suggest_on and hint:
                        msg += f" (did you mean {hint[0]}?)"
                    errs.append(msg)
                rule = VALUE_RULES.get((b.type, p.name))
                if rule and not re.fullmatch(rule, p.value):
                    errs.append(f"Block '{b.name}': invalid value '{p.value}' for parameter '{p.name}'")

    used = set()
    for ln in spec.lines:
        (sname, sport), (dname, dport) = _port(ln.src), _port(ln.dst)
        for text, name in ((ln.src, sname), (ln.dst, dname)):
            if name is None:
                errs.append(f"Line end '{text}' must look like BlockName/portNumber, for example Gain/1")
        if sname is None or dname is None:
            continue
        for text, name, port, kind in ((ln.src, sname, sport, "output"), (ln.dst, dname, dport, "input")):
            b = names.get(name)
            if b is None:
                errs.append(f"Line {ln.src} -> {ln.dst}: there is no block named '{name}'")
            elif b.type in BLOCKS:
                n = BLOCKS[b.type][2] if kind == "output" else _n_inputs(b.type, {p.name: p.value for p in b.params})
                if port > n:
                    errs.append(f"Block '{name}' has {n} {kind} port(s), so '{text}' does not exist")
        if ln.dst in used:
            errs.append(f"Input port '{ln.dst}' is connected twice")
        used.add(ln.dst)

    if required_var and not any(
        p.name == "VariableName" and p.value == required_var
        for b in spec.blocks if b.type.endswith("To Workspace") for p in b.params
    ):
        errs.append(f"No To Workspace block logs a variable named '{required_var}'")
    return list(dict.fromkeys(errs))


def _q(text: str) -> str:
    return text.replace("'", "''")


def to_matlab(spec: ModelSpec) -> str:
    """Write the MATLAB script for a spec that passed spec_errors."""
    out = ["model = 'm';", "new_system(model);"]
    for b in spec.blocks:
        out.append(f"add_block('{_q(b.type)}', [model '/{b.name}']);")
        if b.params:
            pairs = ", ".join(f"'{_q(p.name)}', '{_q(p.value)}'" for p in b.params)
            out.append(f"set_param([model '/{b.name}'], {pairs});")
    for ln in spec.lines:
        out.append(f"add_line(model, '{_q(ln.src)}', '{_q(ln.dst)}');")
    out += [f"set_param(model, 'StopTime', '{spec.stop_time!r}');", "sim(model);"]
    return "\n".join(out) + "\n"
