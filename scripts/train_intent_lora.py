import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForSequenceClassification, AutoTokenizer

torch.manual_seed(7)
random.seed(7)
torch.set_num_threads(2)

BASE = "distilbert-base-uncased"
LABELS = ["support", "refund"]
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("models/intent_lora")


def load(path):
    rows = [
        json.loads(l)
        for l in Path(path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    return [r["request"] for r in rows], [LABELS.index(r["expected"]) for r in rows]


tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=2)
cfg = LoraConfig(
    r=8,
    lora_alpha=16,
    lora_dropout=0.1,
    target_modules=["q_lin", "v_lin"],
    modules_to_save=["pre_classifier", "classifier"],
    task_type="SEQ_CLS",
)
model = get_peft_model(model, cfg)
model.print_trainable_parameters()

xs, ys = load(sys.argv[1] if len(sys.argv) > 1 else "data/intent_train.jsonl")
tx, ty = load("data/intent_test.jsonl")
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=3e-4)

start = time.time()
model.train()
for epoch in range(3):
    order = list(range(len(xs)))
    random.shuffle(order)
    total = 0.0
    for i in range(0, len(order), 16):
        idx = order[i : i + 16]
        enc = tok(
            [xs[j] for j in idx],
            padding=True,
            truncation=True,
            max_length=48,
            return_tensors="pt",
        )
        out = model(**enc, labels=torch.tensor([ys[j] for j in idx]))
        out.loss.backward()
        opt.step()
        opt.zero_grad()
        total += out.loss.item() * len(idx)
    print(
        f"epoch {epoch + 1} loss {total / len(xs):.4f} elapsed {time.time() - start:.0f}s",
        flush=True,
    )

model.eval()
preds, lat = [], []
with torch.no_grad():
    for t in tx:
        s = time.perf_counter()
        enc = tok([t], truncation=True, max_length=48, return_tensors="pt")
        preds.append(int(model(**enc).logits.argmax(-1)))
        lat.append((time.perf_counter() - s) * 1000)
acc = sum(int(p == y) for p, y in zip(preds, ty)) / len(ty)
print(
    f"\nTEST accuracy: {acc:.1%} ({sum(int(p == y) for p, y in zip(preds, ty))}/{len(ty)})"
)
print(f"mean latency per prediction: {np.mean(lat):.1f} ms")
for t, p, y in zip(tx, preds, ty):
    if p != y:
        print("MISS expected", LABELS[y], "->", LABELS[p], "|", t)

OUT.mkdir(parents=True, exist_ok=True)
model.save_pretrained(OUT)
print("adapter saved to", OUT)
