# Offline LLM Agent for Simulink Model Generation

A local LLM (run with Ollama, fully offline) writes a Simulink model. The pipeline checks the answer,
runs it in MATLAB, sends any errors back to the model, and logs tokens and time for every attempt.
It compares models and two output styles on the same 16 benchmark tasks:

- **code mode**: the model writes a MATLAB script.
- **json mode**: the model returns a JSON spec (checked with Pydantic) and our code writes the MATLAB. Before MATLAB runs,
  the spec is also checked for real block types, allowed parameter names and value formats, ports that exist,
  input ports connected twice, and well-formed block names and line ends.

```
generate  ->  validate  --(problems found)-->  record  --(attempts left, not stuck)-->  generate
                 |                                ^
                 +--(clean)-->  run in MATLAB  ---+
```

## What you need

| Tool | Notes |
|---|---|
| Python 3.10 or newer | check with `python --version` |
| Git | to clone the repo |
| [Ollama](https://ollama.com/download) | runs the models locally |
| MATLAB with Simulink | used: R2026b, Simulink 26.2. The command `matlab` must work in a terminal |
| 8 GB RAM or more | a 3B model needs about 2.5 GB, MATLAB another 2-3 GB; close other apps for long runs |
| About 6 GB free disk | two 3B models are about 4 GB |

Developed and tested on Windows 11 with PowerShell. On Linux or macOS the steps are the same except the
virtual-environment activation line (shown below).

## Setup (once)

**1. Get the code**
```
git clone https://github.com/sac23nht/Offline-LLM-Agent-for-Simulink-Model-Generation.git
cd Offline-LLM-Agent-for-Simulink-Model-Generation
```

**2. Create a Python environment and install the packages**
```
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

**3. Download the two models** (needs internet once, about 4 GB)
```
ollama pull llama3.2:3b
ollama pull qwen2.5:3b
```

**4. Check that MATLAB starts from the terminal**
```
matlab -batch "disp(1+1)"
```
It should print `2`. If the command is not found, add the folder `...\MATLAB\R20xx\bin` to your PATH and open a new terminal.

**5. Run the tests** (no Ollama or MATLAB needed, they use fakes)
```
pytest -q
```
Expected: all tests pass.

## Run

Start Ollama first. On Windows it usually runs in the background after installation; check with `ollama list`.
If it prints an error, run `ollama serve` in a separate terminal and leave that window open.

Run everything from the project folder with the environment active.

**One task, one model** (about 2-4 minutes, most of it MATLAB starting):
```
python harness/graph.py int_gain_01 --knowledge
```
Expected last lines: `attempt 1: ok  success=True value=20.0`, then a JSON summary with `"success": true`.

**All 16 development tasks, both models, in code mode:**
```
python harness/graph.py all --knowledge --models llama3.2:3b,qwen2.5:3b
```

**The same in json mode (structured output):**
```
python harness/graph.py all --knowledge --mode json --models llama3.2:3b,qwen2.5:3b
```

**Compare all runs in one table:**
```
python harness/report.py
```

A full run takes hours on a CPU laptop. If it stops, run the same command again with `--resume`; finished
tasks are skipped. Every attempt is appended to `results/run_log.jsonl`.

### Options

| Option | Meaning |
|---|---|
| `--knowledge` | add `harness/knowledge.txt` (or `knowledge_json.txt`) with real block and parameter names to the prompt |
| `--suggest` | add "did you mean ..." hints to error messages (block types, and parameter names in json mode); off in the results below |
| `--mode json` | structured-output mode instead of code mode |
| `--model NAME` / `--models A,B` | one model, or several run one after another |
| `--max-iter N` | attempts per task (default 3) |
| `--resume` | with `all`: skip tasks already finished for this setting |
| `--draw` | print the pipeline as a Mermaid diagram |

### Reading the report

One row per setting: **solved %** (ran and gave the expected value), **ran but wrong %**, **stuck/failed %**,
how many attempts the validator rejected, tokens per solved task, and average seconds per task.
Seconds depend on the machine and what else it is running; tokens are the better comparison.
The validator column is not comparable across modes: code mode only checks block names, json mode also checks
parameters, ports and duplicate inputs.

## Results so far (16 dev tasks, 3 attempts, temperature 0, seed 42, CPU laptop)

| Model | Mode | Solved | Ran but wrong | Stuck/failed |
|---|---|---|---|---|
| llama3.2:3b | code | 68.8% | 0% | 31.2% |
| llama3.2:3b | json | 43.8% | 12.5% | 43.8% |
| qwen2.5:3b | code | 43.8% | 0% | 56.2% |
| qwen2.5:3b | json | 62.5% | 12.5% | 25.0% |

Small sample (16 tasks, one seed): one task is 6.25 percentage points. Five more tasks are held out and not yet used (4 numeric, 1 refusal).
Some expected values in `tests/tasks.json` were derived by hand and not yet checked in MATLAB.

## Project layout

```
harness/graph.py            the pipeline (LangGraph) and the command line
harness/tools.py            prompts, Ollama calls, MATLAB runner, answer check, logging
harness/validators.py       pull code out of a reply, flag invented block paths
harness/spec.py             json mode: Pydantic schema, spec checks (types, parameters, ports), MATLAB writer
harness/knowledge.txt       block and parameter names for code mode (--knowledge)
harness/knowledge_json.txt  the same for json mode
harness/report.py           the comparison table
harness/gen_valid_blocks.py optional: rebuild tests/valid_blocks.txt from your Simulink install
tests/tasks.json            27 tasks (20 numeric, 4 refusal, 3 format); the runs use the 16 numeric dev tasks
tests/test_*.py             unit tests
results/run_log.jsonl       one line per attempt and per task
```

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

See `LICENSE`.
