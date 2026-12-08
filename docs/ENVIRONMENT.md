# Environment used for the published results

Everything needed to rebuild the setup later. Results in `README.md` and `docs/FINDINGS.md` come from this setup.

## Hardware and OS

- Windows 11, PowerShell
- Laptop, CPU only (no GPU), 8 GB RAM
- Free RAM mattered: with only about 1 GB free, runs froze. Close browsers and chat apps for long runs.

## Software

| Component | Version |
|---|---|
| Ollama | 0.40.15 |
| Models | `llama3.2:3b` (2.0 GB), `qwen2.5:3b` (1.9 GB) |
| MATLAB | R2026b |
| Simulink | 26.2 |
| Python | 3.10.11 (CPython, Windows, Microsoft Store build) |
| Python packages | `requirements.txt`; exact versions used are in `requirements-lock.txt` |

`requirements-lock.txt` lists the exact package versions installed in the project's Windows environment (read from the
installed package metadata). `colorama` is Windows-only and can be dropped on Linux or macOS.

## Run settings (set in `harness/tools.py` and the command line)

| Setting | Value |
|---|---|
| Temperature | 0 |
| Seed | 42 |
| Context window (`num_ctx`) | 4096 |
| Max generated tokens (`num_predict`) | 1200 |
| Model call timeout | 10 minutes |
| MATLAB timeout per run | 180 s |
| Attempts per task (`--max-iter`) | 3 |
| Stuck rule | same error text twice in a row |
| Knowledge sheet | on (`--knowledge`) |
| Hints (`--suggest`) | off |
| Ollama | `OLLAMA_KEEP_ALIVE=0`, so the model leaves memory before MATLAB starts |

## Commands used

```
python harness/graph.py all --knowledge --models llama3.2:3b,qwen2.5:3b
python harness/graph.py all --knowledge --mode json --models llama3.2:3b,qwen2.5:3b
python harness/report.py
```

## Rebuilding on a new machine

1. Install Python, Git, Ollama and MATLAB with Simulink.
2. `ollama pull llama3.2:3b` and `ollama pull qwen2.5:3b`
3. Create the environment and `pip install -r requirements.txt` (or `requirements-lock.txt`).
4. `matlab -batch "disp(1+1)"` should print 2.
5. `python harness/gen_valid_blocks.py` if your Simulink version differs, because block paths can change between releases.
6. `pytest -q`, then a single task: `python harness/graph.py int_gain_01 --knowledge`.

Timings vary with free memory and what else is running; token counts repeat exactly with the settings above.
