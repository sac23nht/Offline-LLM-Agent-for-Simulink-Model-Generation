# Example scripts: "ran but wrong"

The four JSON-mode attempts that ran in MATLAB but returned a wrong value. They are the scripts the pipeline generated
from the model's JSON spec (`to_matlab` in `harness/spec.py`), saved from `results/runs/` (which is not tracked in git).

| File | Task | Model | Attempt | Value | Expected |
|---|---|---|---|---|---|
| `sum_01_llama3.2-3b_json_attempt2_wrong0.m` | `sum_01` | llama3.2:3b | 2 | 0.0 | 7 |
| `decay_01_llama3.2-3b_json_attempt1_wrong0.m` | `decay_01` | llama3.2:3b | 1 | 0.0 | 0.1353 |
| `sine_int_01_qwen2.5-3b_json_attempt1_wrong0.m` | `sine_int_01` | qwen2.5:3b | 1 | 0.0 | 2 |
| `pcontrol_01_qwen2.5-3b_json_attempt2_wrong0.m` | `pcontrol_01` | qwen2.5:3b | 2 | 0.0 | 0.99995 |

**What they have in common:** in every script, the `To Workspace` block (named `Out`) that logs `y` has no `add_line`
into it. Its input is unconnected, so the logged signal is 0.0. The validator checks that ports exist and are not wired
twice, but not that every input is connected, so these passed validation.

Secondary mistake in `pcontrol_01`: the Step block sets `Before` to 1 instead of leaving it at 0 and setting the final
value, so the step does not step.

Each script also ends with the small tail that `harness/tools.py` appends to find the logged variable.
