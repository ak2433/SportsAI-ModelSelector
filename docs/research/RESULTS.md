# Verified research results

On November 30, 2026, Qwen2.5 3B answered all 120 items in a fixed, four-sport
benchmark with the evidence table supplied. It scored **71/120 (59.2%)** under
the original scoring protocol. There were 108 format-valid predictions, 12
invalid predictions, zero missing responses and zero exclusions. The four-item
Retrosheet pipeline pilot scored 3/4 and is separate from the reported aggregate.

| Sport | Correct / scoreable | Accuracy | Invalid | Client latency p50 |
| --- | ---: | ---: | ---: | ---: |
| Baseball | 19/30 | 63.3% | 2 | 179 ms |
| American football | 18/30 | 60.0% | 3 | 198 ms |
| Cricket | 18/30 | 60.0% | 3 | 184 ms |
| Soccer | 16/30 | 53.3% | 4 | 169 ms |
| All | 71/120 | 59.2% | 12 | 185 ms |

| Task | Correct / scoreable | Accuracy | Invalid |
| --- | ---: | ---: | ---: |
| Retrieval | 32/32 | 100.0% | 0 |
| Calculation | 25/32 | 78.1% | 0 |
| Filtering | 11/28 | 39.3% | 12 |
| Multi-step | 3/28 | 10.7% | 0 |

Difficulty results were 32/32 easy, 36/60 medium, and 3/28 hard. The strongest
descriptive contrast was between retrieving a value from the supplied table
and computing the absolute difference between two team-level differences.
All multi-step answers were parseable, so response formatting did not account
for the multi-step errors. All 12 invalid filtering answers were a choice
letter followed by a period. A post hoc sensitivity check removing just that
period makes 10 of the 12 correct, yielding 21/28 in filtering and 81/120
overall. The release score remains 71/120.

Across 120 requests, nearest-rank client latency was 185 ms at p50 and 238 ms
at p95, with a mean of 187 ms. Ollama reported 16,375 input tokens and 315 output
tokens in total. Tool calls were zero by construction. Monetary cost was
unobserved. The run used Ollama 0.40.16 and model digest
`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.
No other local model was installed for comparison.

![Qwen2.5 3B strict accuracy by task](results/v1.0/accuracy_by_task.png)

See the [accuracy-by-sport figure](results/v1.0/accuracy_by_sport.png),
[latency-by-sport figure](results/v1.0/latency_by_sport.png),
[aggregate CSV](results/v1.0/metrics.csv),
[run metadata and aggregate JSON](results/v1.0/evaluation.json), and
[benchmark and file digests](results/v1.0/benchmark_lock.json).
The original response text and per-question scoring stay with the local
run directory. See the [methodology](METHODOLOGY.md) for the protocol.

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
Soccer data and the footer logo are from StatsBomb Open Data. [Source terms](https://github.com/statsbomb/open-data#terms--conditions).
