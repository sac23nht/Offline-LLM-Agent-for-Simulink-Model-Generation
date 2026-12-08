# Findings

What the experiments showed, what they cost, and what they cannot tell us yet.
Setup: 16 development tasks, 3 attempts per task, temperature 0, seed 42, `llama3.2:3b` and `qwen2.5:3b` on an 8 GB
CPU laptop. See [ENVIRONMENT.md](ENVIRONMENT.md).

## 1. Small models invent Simulink blocks, and a reference sheet plus validation removes that

In the first test (the easiest task, Step, Gain, Integrator, answer 20), llama invented 4 of 4 block paths and qwen
3 of 4, so MATLAB could not run the model. MATLAB only reported the first missing block ("Not enough input arguments"),
which hides the cause. The validator lists all of them.

- Adding a knowledge sheet (real block paths, parameter names, wiring syntax, one worked example) brought attempts
  rejected for invented blocks to 0% across the 16 tasks, for both models.
- The cost is about 580 extra prompt tokens on every call.
- Plain "unknown block" feedback did not teach the models the right name. They switched libraries or dropped the
  path prefix. "Did you mean ..." hints helped llama pass the name check, but it then failed on a later error.
- Validating before running saves 40 to 55 s of MATLAB start-up for each rejected attempt.

Limit: the sheet lists every block the tasks use, so this shows behaviour with a reference sheet, not general knowledge.

## 2. What fails once block names are fixed (code mode)

Reading the last attempt of each failed task:

| Failure type | llama | qwen |
|---|---|---|
| Wrong port or block name in `add_line` (including the model name inside the path) | 4 | 6 |
| Invalid or invented `set_param` parameter | 0 | 3 |
| Two lines into one input port | 1 | 0 |

Whenever a script ran, the value was right (0% "ran but wrong" in code mode). The failures are wiring and parameter
mistakes, not wrong ideas. Tasks needing feedback loops or several inputs (`fb_01`, `pcontrol_01`, `osc_01`,
`decay_01`, `sum3_01`) were the hardest in code mode.

## 3. Structured output helps one model and hurts the other

In JSON mode the model returns a spec that must fit a Pydantic schema (enforced through Ollama's JSON-schema
output), and `spec.py` checks it and writes the MATLAB, so the model never writes `add_line`.

| Model | Code mode | JSON mode | Tokens per solved task |
|---|---|---|---|
| llama3.2:3b | 68.8% (11/16) | 43.8% (7/16) | 2134 to 4798 |
| qwen2.5:3b | 43.8% (7/16) | 62.5% (10/16) | 4356 to 2570 |

- Invented block names disappeared in JSON mode for both models. What remains is wiring: ports that do not exist and
  input ports connected twice.
- The 95% intervals overlap heavily (for example llama code 44% to 86% against llama JSON 23% to 67%). Read this as a
  hypothesis: qwen made fewer wiring mistakes once code wrote the wiring, while llama did better writing code itself.
  It needs more seeds and tasks.
- The "rejected by validator" column (67.9% llama JSON, 50.0% qwen JSON, 0% code mode) cannot be compared across modes,
  because the JSON check also tests ports and parameters.

## 4. The repair loop helps in JSON mode more than in code mode

- Code mode: only one task (llama, `sine_int_01`) was solved on a later attempt. Most failing tasks were stopped by the
  stuck rule after the model repeated identical code.
- JSON mode: qwen solved `prod_01` on the second attempt after a line-format error. Other tasks were stopped because the
  same error came back (qwen `sub_01` and `osc_01`, llama `osc_01` and `pcontrol_01`).
- The feedback says what is wrong, not what is allowed. On `sum3_01`, qwen tried `'1++2++3'`, then `'1,2,3'`, then
  `'1:3'` for the Sum block's `Inputs` setting, and never a valid format. Each invalid value also left the block with 0
  ports, which added further port errors. Parameter-name hints exist behind `--suggest` but were off in these runs;
  hints for parameter values do not exist yet.

## 5. "Ran but wrong" results: the output block was never wired

In JSON mode 2 of 16 tasks per model ran but gave a wrong value: llama `sum_01` and `decay_01`, qwen `sine_int_01` and
`pcontrol_01`. All four returned exactly 0.0. The saved scripts (in [`results/examples/`](../results/examples/)) show
the same fault in each: the `To Workspace` block that logs `y` has no `add_line` going into it, so it logs zeros.
The rest of each model was mostly right. In `sine_int_01`, for example, only the last connection (Integrator to
`To Workspace`) is missing.

The validator did not catch this because it checks that wired ports exist and that no input is wired twice, but not that
every input is connected. This is the next validator check to add, and it would turn four silent wrong answers into
clear errors the model can fix. `decay_01` is not an answer-key problem, because qwen solved the same task (0.1353,
equal to e to the minus 2).

## 6. Latency and reproducibility

- Generation ran at about 3 to 4.6 tokens per second on the CPU laptop, so a 300-token script takes about 90 s.
- MATLAB start-up (38 to 55 s per run) is a large share of each attempt.
- With temperature 0 and seed 42, token counts and errors repeat exactly between runs. Seconds do not: the same run took
  146.9 s of LLM time once and 188.6 s another time. Compare tokens, treat seconds as a range.
- Two practical problems were fixed: unbounded JSON generation hung a run (now capped at 1200 tokens and a
  10-minute timeout), and low free RAM made runs crawl (the model is unloaded between calls with `OLLAMA_KEEP_ALIVE=0`).

## What this does not show

- 16 tasks and one seed: one task is 6.25 percentage points. Variance needs temperature above 0 with several seeds.
- Tasks are short block chains, not industrial models.
- 3B models on CPU only. VRAM and GPU throughput were not measured.
- Four expected answers (`fb_01`, `osc_01`, `pcontrol_01`, `sum3_01`) are not yet verified in MATLAB.
- The 5 held-out tasks (4 numeric, 1 refusal) are unused, so no prompt was tuned to them. The refusal and format scorers are not written.

## Next steps

1. Several seeds with confidence intervals; verify the four answers; run the held-out tasks once.
2. Add the unconnected-input check and parameter-value hints, and measure the change.
3. Engineering-style tasks (motor with PID control, tank level, mass-spring-damper) with requirement-based checks.
4. Keep one MATLAB session alive between attempts to remove most of the start-up time.
5. LoRA fine-tuning and GPU serving, as a separate project.
