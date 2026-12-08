import json
import random
from pathlib import Path

random.seed(11)
ITEMS = [
    "blender",
    "kettle",
    "laptop stand",
    "monitor",
    "headphones",
    "desk lamp",
    "backpack",
    "webcam",
    "keyboard",
    "toaster",
    "phone case",
    "air fryer",
    "router",
    "speaker",
]
PROBLEMS = [
    "arrived broken",
    "stopped working after two days",
    "never arrived",
    "is the wrong size",
    "was not what I ordered",
    "arrived damaged",
    "does not turn on",
    "has a cracked screen",
]

SUPPORT_HARD = [
    "Where can I read about refunds before I buy a {item}?",
    "I'm not after a refund, I want the {item} sorted out.",
    "Don't refund anything, my {item} just needs a software update. How do I do it?",
    "Is a refund possible on a {item} after I open it? Asking for later.",
    "My previous refund went through. Separate issue: how do I track my {item}?",
    "No need to return my money, just tell me how to use the {item}.",
    "Explain the difference between a refund and store credit.",
    "Who approves refund requests at your company?",
    "I have a question, not a complaint: does the {item} come with a refund guarantee?",
    "Please keep my money, I only need the {item} fixed under warranty.",
    "I forgot my username, how do I recover it?",
    "The app crashes when I open my orders page.",
    "How do I download an invoice for my {item}?",
    "Can I change the name on my {item} order?",
]
REFUND_NEW = [
    "I'm unhappy with the {item}. Please refund it.",
    "Rather than a swap, I would like a refund for the {item}.",
    "Put the ${amount} back on my card, the {item} {problem}.",
    "I returned the {item} yesterday, so please issue the refund.",
    "Charge reversal needed: the {item} {problem}.",
    "I changed my mind about the {item}, I'd like my payment returned.",
    "I was billed for a {item} I never received. Refund it.",
    "Please process a refund for order A{order}, the {item} {problem}.",
]


def pool(templates):
    out = set()
    for t in templates:
        for item in ITEMS:
            for problem in PROBLEMS:
                out.add(
                    t.format(
                        item=item,
                        problem=problem,
                        amount=random.randint(10, 300),
                        order=random.randint(2000, 2999),
                    )
                )
    return sorted(out)


def read(path):
    return [
        json.loads(l)
        for l in Path(path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]


old = read("data/intent_train.jsonl")
blocked = {r["request"] for r in read("data/intent_test.jsonl")} | {
    r["request"] for r in read("evals/classify_cases.jsonl")
}
have = {r["request"] for r in old}
new = []
for label, templates in (("support", SUPPORT_HARD), ("refund", REFUND_NEW)):
    cands = [c for c in pool(templates) if c not in blocked and c not in have]
    for c in random.sample(cands, min(100, len(cands))):
        new.append({"request": c, "expected": label})
train = old + new
random.shuffle(train)
assert not ({r["request"] for r in train} & blocked), "overlap with test or golden"
Path("data/intent_train_v2.jsonl").write_text(
    "\n".join(json.dumps(r) for r in train) + "\n", encoding="utf-8"
)
from collections import Counter

print(
    "v2 train:",
    len(train),
    dict(Counter(r["expected"] for r in train)),
    "| added:",
    len(new),
)
