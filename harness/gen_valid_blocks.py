"""Write tests/valid_blocks.txt from your installed Simulink library (needs MATLAB).

Usage: python harness/gen_valid_blocks.py
Keeps the old hand-written list as tests/valid_blocks.starter.txt.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "valid_blocks.txt"
MCODE = """load_system('simulink');
blks = find_system('simulink','SearchDepth',2,'Type','Block');
fid = fopen('RAWFILE','w');
for i = 1:numel(blks)
    fprintf(fid, '%s\\n', strrep(blks{i}, newline, ' '));
end
fclose(fid);
"""


def filter_block_paths(lines) -> list:
    """Keep 'simulink/<Library>/<Block>' paths only (drops library names and deeper levels)."""
    keep = {ln.strip() for ln in lines if ln.strip().startswith("simulink/")
            and ln.strip().replace("//", "").count("/") == 2}
    return sorted(keep)


def main():
    if shutil.which("matlab") is None:
        raise SystemExit("matlab not found on PATH.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        raw = tmp / "blocks_raw.txt"
        (tmp / "gen_blocks.m").write_text(MCODE.replace("RAWFILE", raw.as_posix()), encoding="utf-8")
        cmd = f"run('{(tmp / 'gen_blocks.m').as_posix()}');"
        r = subprocess.run(["matlab", "-batch", cmd], capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not raw.exists():
            raise SystemExit(f"MATLAB failed:\n{r.stderr}")
        paths = filter_block_paths(raw.read_text(encoding="utf-8").splitlines())
    if OUT.exists() and not (OUT.parent / "valid_blocks.starter.txt").exists():
        shutil.copy(OUT, OUT.parent / "valid_blocks.starter.txt")
    header = "# Generated from the installed Simulink library by harness/gen_valid_blocks.py\n"
    OUT.write_text(header + "\n".join(paths) + "\n", encoding="utf-8")
    print(f"wrote {len(paths)} blocks to {OUT}")
    for probe in ("simulink/Sources/Step", "simulink/Math Operations/Gain", "simulink/Continuous/Integrator", "simulink/Sinks/To Workspace"):
        print(f"  {probe}: {probe in paths}")


if __name__ == "__main__":
    main()
