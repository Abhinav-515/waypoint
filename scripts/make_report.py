import json
from pathlib import Path

R = Path("results")
lora = json.loads((R / "bench_lora.json").read_text(encoding="utf-8"))
base = json.loads((R / "bench_base.json").read_text(encoding="utf-8"))
opt = json.loads((R / "bench_optimized.json").read_text(encoding="utf-8"))
assert base["complete"] and opt["complete"], "a prompt run is incomplete"

IN_PRICE, OUT_PRICE = (
    0.30,
    2.50,
)  # USD per 1M tokens, gemini-3.5-flash-lite paid tier (ai.google.dev, Dec 2026)


def cost_per_1000(d):
    n = d["n"]
    return (
        d["input_tokens"] / n * 1000 * IN_PRICE
        + d["output_tokens"] / n * 1000 * OUT_PRICE
    ) / 1e6


def pct(x):
    return f"{x * 100:.0f}%"


v1, v2 = lora["intent_lora"], lora["intent_lora_v2"]
lines = [
    "# Benchmark: prompt optimization vs LoRA fine-tuning",
    "",
    "Task: classify a customer message as `refund` or `support`. Test set: 40 hard held-out cases;",
    "the Gemini calls use a fixed seeded 20-case subset of them to fit the free-tier quota.",
    "",
    "| Option | Accuracy (20-case subset) | Accuracy (all 40) | Mean latency | Est. cost per 1,000 requests |",
    "|---|---|---|---|---|",
    f"| Base prompt (gemini-3.5-flash-lite) | {pct(base['accuracy'])} ({base['correct']}/{base['n']}) | not run | {base['latency_ms_mean']:.0f} ms | ${cost_per_1000(base):.3f} |",
    f"| Optimized prompt (same model) | {pct(opt['accuracy'])} ({opt['correct']}/{opt['n']}) | not run | {opt['latency_ms_mean']:.0f} ms | ${cost_per_1000(opt):.3f} |",
    f"| LoRA v1 (DistilBERT, local CPU) | {pct(v1['acc_20'])} | {pct(v1['acc_40'])} | {v1['latency_ms_mean']:.0f} ms | $0 in API fees |",
    f"| LoRA v2 (DistilBERT, local CPU) | {pct(v2['acc_20'])} | {pct(v2['acc_40'])} | {v2['latency_ms_mean']:.0f} ms | $0 in API fees |",
    "",
    f"Token use per call: base {base['input_tokens'] / base['n']:.0f} in / {base['output_tokens'] / base['n']:.0f} out;",
    f"optimized {opt['input_tokens'] / opt['n']:.0f} in / {opt['output_tokens'] / opt['n']:.0f} out.",
    f"Price used: ${IN_PRICE}/1M input and ${OUT_PRICE}/1M output tokens (paid tier). The benchmark itself ran on the free tier.",
    "One-off cost for LoRA: about 2.5 minutes of CPU training per adapter, adapter size about 3 MB.",
    "",
    "## What the numbers show",
    "- On the 20-case subset, the optimized prompt (100%) beat the base prompt (95%) by one case.",
    "  That is too small a difference to call a winner.",
    "- LoRA v2 matched the base prompt on the subset (95%) at roughly 30 times lower latency and no per-request API fee.",
    "- The optimized prompt costs more per request than the base prompt because it sends about 2.7 times more input tokens.",
    "- Neither Gemini variant was measured on all 40 cases, so they are not directly comparable with the LoRA 40-case numbers.",
    "",
    "## Caveats",
    "- Small sample: with 20 cases, one miss is 5 percentage points. These results are indicative, not statistically significant.",
    "- LoRA v2 was built after seeing v1's mistakes on this same test set, so its score is not a fully blind result.",
    "  Its training data uses generated templates, so it may be weaker on phrasing it has not seen (it still missed an account-lockout message).",
    "- Latency: the Gemini figures include network time and were measured while the API returned 503 overload errors, so they are noisy.",
    "  The base median covers only the 13 calls made after a resume. LoRA latency is CPU-only, 5 passes, on a 2-core laptop.",
    "  The LoRA v1 vs v2 latency gap is most likely a measurement effect, since both models are the same size.",
    "- Cost is an estimate from token counts and list prices. It excludes thinking tokens if the API did not report them.",
    "",
    "## Misses",
    "- Base prompt: " + "; ".join(m["request"] for m in base["misses"]),
    "- Optimized prompt: " + ("; ".join(m["request"] for m in opt["misses"]) or "none"),
]
Path("results/BENCHMARK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
