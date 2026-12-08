import json
import random
import statistics
import time
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForSequenceClassification, AutoTokenizer

torch.set_num_threads(2)
BASE = "distilbert-base-uncased"
LABELS = ["support", "refund"]
REPEATS = 5


def read(path):
    return [
        json.loads(l)
        for l in Path(path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]


test = read("data/intent_test.jsonl")
rng = random.Random(5)
subset = []
for label in LABELS:
    rows = [r for r in test if r["expected"] == label]
    subset += rng.sample(rows, 10)
Path("data/intent_bench20.jsonl").write_text(
    "\n".join(json.dumps(r) for r in subset) + "\n", encoding="utf-8"
)
subset_texts = {r["request"] for r in subset}

tok = AutoTokenizer.from_pretrained(BASE)
results = {}
for name in ("intent_lora", "intent_lora_v2"):
    base = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=2)
    model = PeftModel.from_pretrained(base, "models/" + name)
    model.eval()

    def predict(text, model=model):
        enc = tok([text], truncation=True, max_length=48, return_tensors="pt")
        with torch.no_grad():
            return LABELS[int(model(**enc).logits.argmax(-1))]

    predict("warm up")
    preds, times = {}, []
    for rep in range(REPEATS):
        for r in test:
            s = time.perf_counter()
            p = predict(r["request"])
            times.append((time.perf_counter() - s) * 1000)
            preds[r["request"]] = p
    acc_all = sum(preds[r["request"]] == r["expected"] for r in test) / len(test)
    acc_sub = sum(preds[r["request"]] == r["expected"] for r in subset) / len(subset)
    results[name] = {
        "acc_40": round(acc_all, 3),
        "acc_20": round(acc_sub, 3),
        "latency_ms_mean": round(statistics.mean(times), 1),
        "latency_ms_median": round(statistics.median(times), 1),
    }
    print(name, results[name], flush=True)

Path("results/bench_lora.json").write_text(
    json.dumps(results, indent=2), encoding="utf-8"
)
print("subset:", len(subset), "rows saved to data/intent_bench20.jsonl")
