import json
from pathlib import Path

import pytest

LABELS = {"refund", "support"}


def read(path):
    return [
        json.loads(l)
        for l in Path(path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]


@pytest.mark.parametrize(
    "path",
    ["data/intent_train.jsonl", "data/intent_train_v2.jsonl", "data/intent_test.jsonl"],
)
def test_labels_are_valid_and_balanced(path):
    rows = read(path)
    assert rows and {r["expected"] for r in rows} == LABELS
    counts = [sum(r["expected"] == l for r in rows) for l in LABELS]
    assert min(counts) / max(counts) > 0.8


@pytest.mark.parametrize(
    "train", ["data/intent_train.jsonl", "data/intent_train_v2.jsonl"]
)
def test_no_leakage_into_test_or_golden(train):
    train_texts = {r["request"] for r in read(train)}
    held_out = {r["request"] for r in read("data/intent_test.jsonl")} | {
        r["request"] for r in read("evals/classify_cases.jsonl")
    }
    assert not (train_texts & held_out)


def test_v2_adds_refund_word_negatives():
    def negatives(path):
        return sum(
            "refund" in r["request"].lower()
            for r in read(path)
            if r["expected"] == "support"
        )

    assert negatives("data/intent_train_v2.jsonl") > negatives(
        "data/intent_train.jsonl"
    )


@pytest.mark.parametrize("folder", ["models/intent_lora", "models/intent_lora_v2"])
def test_adapter_files_exist(folder):
    assert (Path(folder) / "adapter_config.json").exists()
    assert (Path(folder) / "adapter_model.safetensors").exists()
