import json
from collections import Counter
from pathlib import Path

TASKS = json.loads((Path(__file__).parent / "tasks.json").read_text(encoding="utf-8"))["tasks"]


def test_ids_unique():
    ids = [t["id"] for t in TASKS]
    assert len(ids) == len(set(ids))


def test_category_mix():
    c = Counter(t["category"] for t in TASKS)
    assert c == {"easy": 8, "medium": 8, "hard": 4, "trap": 4, "format": 3}


def test_heldout_about_20_percent_and_not_empty():
    n = sum(t["split"] == "heldout" for t in TASKS)
    assert 0.15 <= n / len(TASKS) <= 0.30


def test_every_task_has_prompt_and_check():
    for t in TASKS:
        assert t["prompt"] and t["check"]["type"] in {"numeric", "refusal", "format"}
