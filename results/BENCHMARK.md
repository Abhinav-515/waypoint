# Benchmark: prompt optimization vs LoRA fine-tuning

Task: classify a customer message as `refund` or `support`. Test set: 40 hard held-out cases;
the Gemini calls use a fixed seeded 20-case subset of them to fit the free-tier quota.

| Option | Accuracy (20-case subset) | Accuracy (all 40) | Mean latency | Est. cost per 1,000 requests |
|---|---|---|---|---|
| Base prompt (gemini-3.5-flash-lite) | 95% (19/20) | not run | 1759 ms | $0.043 |
| Optimized prompt (same model) | 100% (20/20) | not run | 2962 ms | $0.075 |
| LoRA v1 (DistilBERT, local CPU) | 75% | 78% | 64 ms | $0 in API fees |
| LoRA v2 (DistilBERT, local CPU) | 95% | 90% | 53 ms | $0 in API fees |

Token use per call: base 60 in / 10 out;
optimized 160 in / 11 out.
Price used: $0.3/1M input and $2.5/1M output tokens (paid tier). The benchmark itself ran on the free tier.
One-off cost for LoRA: about 2.5 minutes of CPU training per adapter, adapter size about 3 MB.

## What the numbers show
- On the 20-case subset, the optimized prompt (100%) beat the base prompt (95%) by one case.
  That is too small a difference to call a winner.
- LoRA v2 matched the base prompt on the subset (95%) at roughly 30 times lower latency and no per-request API fee.
- The optimized prompt costs more per request than the base prompt because it sends about 2.7 times more input tokens.
- Neither Gemini variant was measured on all 40 cases, so they are not directly comparable with the LoRA 40-case numbers.

## Caveats
- Small sample: with 20 cases, one miss is 5 percentage points. These results are indicative, not statistically significant.
- LoRA v2 was built after seeing v1's mistakes on this same test set, so its score is not a fully blind result.
  Its training data uses generated templates, so it may be weaker on phrasing it has not seen (it still missed an account-lockout message).
- Latency: the Gemini figures include network time and were measured while the API returned 503 overload errors, so they are noisy.
  The base median covers only the 13 calls made after a resume. LoRA latency is CPU-only, 5 passes, on a 2-core laptop.
  The LoRA v1 vs v2 latency gap is most likely a measurement effect, since both models are the same size.
- Cost is an estimate from token counts and list prices. It excludes thinking tokens if the API did not report them.

## Misses
- Base prompt: How long does a refund usually take to reach my bank?
- Optimized prompt: none
