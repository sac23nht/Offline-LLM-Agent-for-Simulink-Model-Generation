"""Check LLM output: pull the code out of a reply and flag invented Simulink blocks."""
import re
from pathlib import Path

DEFAULT_BLOCKS = Path(__file__).resolve().parent.parent / "tests" / "valid_blocks.txt"
_ADD_BLOCK = re.compile(r"""add_block\s*\(\s*(['"])(.+?)\1""")
_FENCE = re.compile(r"```[a-zA-Z]*\n(.*?)```", re.DOTALL)


def load_valid_blocks(path=DEFAULT_BLOCKS) -> set:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return {ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")}


def extract_code(text: str) -> str:
    """First fenced code block of a reply, or the whole reply if there is no fence."""
    m = _FENCE.search(text)
    return m.group(1) if m else text


def extract_blocks(code: str) -> list:
    return [m.group(2) for m in _ADD_BLOCK.finditer(code)]


def suggest(block: str, valid) -> list:
    """Valid blocks with the same final name under another library."""
    name = block.rsplit("/", 1)[-1].lower()
    return [v for v in sorted(valid) if v.rsplit("/", 1)[-1].lower() == name]


def block_errors(code: str, valid=None, suggest_on: bool = False) -> list:
    """One message per invented block path. Empty list = no problems found."""
    if not code or not code.strip():
        return ["Empty code"]
    valid = load_valid_blocks() if valid is None else set(valid)
    out = []
    for b in dict.fromkeys(extract_blocks(code)):  # unique, order kept
        if b not in valid:
            msg = f"Unknown block: {b}"
            if suggest_on and suggest(b, valid):
                msg += f" (did you mean {suggest(b, valid)[0]}?)"
            out.append(msg)
    return out
