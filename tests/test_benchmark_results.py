import json
from pathlib import Path

import pytest


def read(path):
    return [
        json.loads(l)
        for l in Path(path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]


def test_bench20_is_balanced_subset_of_test_set():
    subset = read("data/intent_bench20.jsonl")
    test = {r["request"]: r["expected"] for r in read("data/intent_test.jsonl")}
    assert len(subset) == 20
    assert all(test.get(r["request"]) == r["expected"] for r in subset)
    assert sum(r["expected"] == "refund" for r in subset) == 10


@pytest.mark.parametrize("variant", ["base", "optimized"])
def test_prompt_results_are_complete_and_consistent(variant):
    d = json.loads(Path(f"results/bench_{variant}.json").read_text(encoding="utf-8"))
    assert d["complete"] is True and d["n"] == 20
    assert d["accuracy"] == round(d["correct"] / d["n"], 3)
    assert len(d["misses"]) == d["n"] - d["correct"]
    assert d["input_tokens"] > 0 and d["latency_ms_mean"] > 0


def test_lora_results_have_both_adapters():
    d = json.loads(Path("results/bench_lora.json").read_text(encoding="utf-8"))
    assert set(d) == {"intent_lora", "intent_lora_v2"}
    for r in d.values():
        assert (
            0 <= r["acc_40"] <= 1 and 0 <= r["acc_20"] <= 1 and r["latency_ms_mean"] > 0
        )


def test_report_exists_and_keeps_caveats():
    text = Path("results/BENCHMARK.md").read_text(encoding="utf-8")
    assert "## Caveats" in text and "not a fully blind result" in text
