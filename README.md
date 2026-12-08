# Offline LLM Agent for Simulink Model Generation

[![tests](https://github.com/sac23nht/Offline-LLM-Agent-for-Simulink-Model-Generation/actions/workflows/tests.yml/badge.svg)](https://github.com/sac23nht/Offline-LLM-Agent-for-Simulink-Model-Generation/actions/workflows/tests.yml)
![license](https://img.shields.io/badge/license-Apache--2.0-blue)

A small open-source LLM, running **fully offline** with Ollama, writes a Simulink model. A LangGraph pipeline
validates the answer, runs it in headless MATLAB, sends any errors back to the model, and logs tokens and time
for every attempt. The project measures how often 3B models solve the task, which techniques help
(prompt knowledge, validation, structured output), and what each one costs in tokens.

**Why offline?** Engineering models often hold proprietary design knowledge. With a local model, prompts and
models never leave the machine, so there is no external copy, and you decide what is logged and stored.
(This is the motivation for the design. The project does not measure security.)

This is a learning project, built to understand how agent workflows, hallucination handling and LLM
evaluation fit together. Results are a first measurement, not proof (see [Limitations](#limitations)).

## How it works

```mermaid
flowchart LR
    T[tasks.json] --> G
    O["Ollama<br/>llama3.2:3b, qwen2.5:3b"] <--> G[generate]
    G --> V[validate]
    V -- clean --> R["run<br/>headless MATLAB"]
    V -- errors --> C[record]
    R --> C
    C -- "retry, max 3, stop if same error" --> G
    C --> L[("results/run_log.jsonl")]
```

- **generate:** asks the local model. **Code mode:** it writes a MATLAB script. **JSON mode:** it returns a spec
  that fits a Pydantic schema, and the code writes the MATLAB itself.
- **validate:** a free check before MATLAB starts (about 40 to 55 s saved per rejected attempt). Code mode checks every
  block path against the real library list. JSON mode also checks block types, parameter names and value formats,
  that ports exist, that no input is wired twice, and that names and line ends are well formed.
- **run:** executes the script headless and compares the logged value with the known answer.
- **record:** logs the attempt and decides: done, stuck (same error twice), failed (3 attempts) or retry with the errors.

## Results

16 development tasks, 3 attempts per task, temperature 0, seed 42, 3B models on an 8 GB CPU laptop.

![Solved tasks by model and mode](docs/results_solved.png)

| Model | Mode | Solved | 95% interval | Ran but wrong | Stuck/failed | Tokens per solved task |
|---|---|---|---|---|---|---|
| llama3.2:3b | code | 68.8% (11/16) | 44% to 86% | 0% | 31.2% | 2134 |
| llama3.2:3b | json | 43.8% (7/16) | 23% to 67% | 12.5% | 43.8% | 4798 |
| qwen2.5:3b | code | 43.8% (7/16) | 23% to 67% | 0% | 56.2% | 4356 |
| qwen2.5:3b | json | 62.5% (10/16) | 39% to 82% | 12.5% | 25.0% | 2570 |

What the measurements show (details in [docs/FINDINGS.md](docs/FINDINGS.md)):

- **Hallucinated block names:** 7 of 8 block names were invented in the first test. A knowledge sheet in the prompt
  plus validating every block path brought rejected attempts for invented blocks to 0% across the 16 tasks. The sheet
  costs about 580 extra prompt tokens per call.
- **Structured output is model-dependent:** it moved qwen from 43.8% to 62.5% solved with about 41% fewer tokens per
  solved task, and moved llama from 68.8% to 43.8%.
- **The intervals overlap heavily.** With 16 tasks, treat the differences as hints to test, not conclusions.

## Quick start

**Without MATLAB or Ollama** (checks the code and rebuilds the table from the committed log):
```
git clone https://github.com/sac23nht/Offline-LLM-Agent-for-Simulink-Model-Generation.git
cd Offline-LLM-Agent-for-Simulink-Model-Generation
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest -q                         # tests use a fake model and fake MATLAB
python harness/report.py          # results table from results/run_log.jsonl
```

**Full runs need** [Ollama](https://ollama.com/download) and MATLAB with Simulink (used: R2026b, Simulink 26.2; the
command `matlab` must work in a terminal), about 8 GB RAM and 6 GB free disk. Exact versions are in
[docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

```
ollama pull llama3.2:3b
ollama pull qwen2.5:3b
matlab -batch "disp(1+1)"         # should print 2
python harness/graph.py int_gain_01 --knowledge          # one task, expect value=20.0
python harness/graph.py all --knowledge --models llama3.2:3b,qwen2.5:3b                  # code mode
python harness/graph.py all --knowledge --mode json --models llama3.2:3b,qwen2.5:3b      # json mode
python harness/report.py
```

Start Ollama first (`ollama list` should work; otherwise run `ollama serve`). A full run takes hours on a CPU
laptop; if it stops, repeat the command with `--resume` and finished tasks are skipped. Every attempt is appended
to `results/run_log.jsonl`.

### Options

| Option | Meaning |
|---|---|
| `--knowledge` | add `harness/knowledge.txt` (or `knowledge_json.txt`) with real block and parameter names to the prompt |
| `--suggest` | add "did you mean ..." hints to error messages (block types, and parameter names in json mode); off in the results above |
| `--mode json` | structured-output mode instead of code mode |
| `--model NAME` / `--models A,B` | one model, or several run one after another |
| `--max-iter N` | attempts per task (default 3) |
| `--resume` | with `all`: skip tasks already finished for this setting |
| `--draw` | print the pipeline as a Mermaid diagram |

The report's "attempts rejected by validator" column is not comparable across modes: code mode only checks block
names, json mode also checks parameters, ports and duplicate inputs.

To redraw the chart: `pip install matplotlib` and `python harness/plot_results.py`.

## Project layout

```
harness/graph.py            the pipeline (LangGraph) and the command line
harness/tools.py            prompts, Ollama calls, MATLAB runner, answer check, logging
harness/validators.py       pull code out of a reply, flag invented block paths
harness/spec.py             json mode: Pydantic schema, spec checks (types, parameters, ports), MATLAB writer
harness/knowledge.txt       block and parameter names for code mode (--knowledge)
harness/knowledge_json.txt  the same for json mode
harness/report.py           the comparison table
harness/plot_results.py     the results chart with 95% intervals
harness/gen_valid_blocks.py optional: rebuild tests/valid_blocks.txt from your Simulink install
tests/tasks.json            27 tasks (20 numeric, 4 refusal, 3 format); 5 held out (4 numeric, 1 refusal)
tests/test_*.py             32 unit tests
results/run_log.jsonl       one line per attempt and per task
docs/                       findings, environment, chart
```

## Limitations

- **Small sample:** 16 tasks and one seed, so one task is 6.25 percentage points. At temperature 0 with a fixed seed,
  rerunning gives the same output, so variance needs temperature above 0 and several seeds. Not done yet.
- **Toy tasks:** the tasks are short block chains (for example Step, Gain, Integrator). They are not industrial models.
- **Knowledge sheet covers the tasks' blocks,** so the 0% invented-block result shows what a model does with a reference
  sheet, not general Simulink knowledge.
- **Some expected values were derived by hand.** The solved tasks confirm theirs; `fb_01`, `osc_01`, `pcontrol_01` and
  `sum3_01` are not yet verified in MATLAB.
- **Held-out tasks are unused,** reserved for one final evaluation.
- **CPU only:** latency and VRAM on a GPU were not measured. Seconds vary with free memory; token counts are the better comparison.
- **MATLAB is required** for full runs, so the end-to-end pipeline cannot be reproduced without a license.

## Next steps

- Several seeds with confidence intervals, and the held-out run once.
- A validator check for unconnected input ports (in all four "ran but wrong" scripts the `To Workspace` block was never wired, which logs 0.0; see `results/examples/`) and parameter-value hints in the validator feedback.
- Engineering-style tasks with requirement-based checks, instead of block chains.
- Keep one MATLAB session alive between attempts (start-up is most of the 38 to 55 s per run).
- LoRA fine-tuning and GPU serving (vLLM) are planned as a separate project.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ConnectError ... actively refused` | Ollama is not running: start it (`ollama serve`) |
| `ModuleNotFoundError` | the environment is not active: run the activate line again |
| `matlab` is not recognised | add MATLAB's `bin` folder to PATH, open a new terminal |
| Runs freeze or crawl | low free RAM: close browsers and chat apps; on Windows also set `OLLAMA_KEEP_ALIVE=0` before `ollama serve` so the model leaves memory before MATLAB starts |
| Wrong block names for your MATLAB version | run `python harness/gen_valid_blocks.py` once |
| `ollama pull` fails: not enough disk | free about 6 GB |

## License

Apache-2.0, see `LICENSE`.
