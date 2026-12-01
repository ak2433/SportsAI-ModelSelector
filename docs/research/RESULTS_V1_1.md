# SportsAI v1.1 model comparison

Can task-specific differences between small local language models inform model
selection for sports questions? On the locked 120-item evidence-assisted
benchmark, Phi-3.5 Mini led on two-cell addition and Qwen2.5 3B had lower
observed latency. Both models scored 32/32 on direct lookups and 3/28 on
multi-step arithmetic. The paired overall accuracy interval spans zero.

## Benchmark verification

The same 30 questions per sport were used for baseball, American football,
cricket, and soccer. Their evidence comes from Retrosheet plays, nflverse
play-by-play, Cricsheet deliveries, and StatsBomb Open Data events, with
match-level metadata where applicable. Phase 1 audited eight local tables.
Phase 2 matched the seven Parquet files used by the benchmark to their
published hashes, independently reduced the underlying source rows in Python,
and reconstructed the evidence and answers for **120/120** items. A
representative review covered one item from every sport-by-category cell
(16 items). The check confirmed match and team scope, the task operation,
zero tolerance for numeric counts, choice mappings, unique question and match
IDs, and the exact fields sent to the model. It found zero objective item
errors or unintended reference fields in prompts. The locked benchmark
fingerprint is unchanged. [Source audit](DATA_VALIDATION.md) ·
[Verification JSON](results/v1.1/verification.json) ·
[Benchmark lock](results/v1.0/benchmark_lock.json).

The historical category named `filtering` is a two-team comparison with a
tie option. Difficulty labels encode the template's operations. Direct-lookup
answers are present as cells by design, so the benchmark measures evidence
use, reading and operations on supplied data.

## Original result and independent replay

The November 30 baseline scored **71/120 strict**. The strict evaluator
reproduced that result byte for byte. The new policy accepts a single choice
letter with harmless decoration. All 12 original invalid responses were
letters followed by a period. Ten became correct and two became wrong but
valid, giving **81/120 normalized**. This policy was motivated by inspecting
the original Qwen outputs and fixed before scoring the second model. The
original strict result, protocol and files are retained. The fresh Qwen run
also reproduced all 120 original raw response strings. [Original report](RESULTS.md) ·
[Original responses rescored](results/v1.1/original_qwen_normalized.json) ·
[Scoring policy](METHODOLOGY.md#v11-dual-scoring-and-matched-comparison).

## Matched runs

On December 1, 2026, both checkpoints answered the same items in the same
order on local Ollama 0.40.16. Phi ran first, followed by Qwen after Ollama
became idle. Each received the same evidence, user question, system prompt,
temperature 0, seed 4900, 2,048-token context, 32-token output cap and
90-second timeout. Each model used its native prompt template, tokenizer and
stop configuration. The selected checkpoint sizes and quantizations differ.
Hosts, runtimes, and order affect timing. [Run settings and exact checkpoint
digests](results/v1.1/comparison.json).

| Model | Local checkpoint | Strict | Normalized | Normalized Wilson 95% | Invalid strict → normalized |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen2.5 3B | `qwen2.5:3b`, 3.1B Q4_K_M | 71/120 (59.2%) | 81/120 (67.5%) | 58.7%–75.2% | 12 → 0 |
| Phi-3.5 Mini | `phi3.5:3.8b`, 3.8B Q4_0 | 85/120 (70.8%) | 85/120 (70.8%) | 62.2%–78.2% | 8 → 8 |

There were no missing or excluded items. Phi’s four invalid choice responses
added the team name to the label. Two multi-step answers supplied competing
values and two reached the output cap. The fixed normalization grammar still
rejected these. Phi’s normalized lead was **4/120 (+3.3 percentage points)**.
Both were correct on 76 items, Qwen alone on five, Phi alone on nine, and
neither on 30. The paired sport-stratified bootstrap interval on the overall
gap was **−2.5 to +9.2 percentage points**.

Phi was selected before inference as the single additional download. It is an
MIT-licensed checkpoint in a different family. Ollama lists a 2.2 GB package.
The host reported 51 GiB disk free and 16 GiB of memory before inference. The
Ollama GPU runner reported about 3.0 GB resident for Phi and 2.1 GB for Qwen
when observed separately. [Ollama package](https://ollama.com/library/phi3.5:3.8b) ·
[Microsoft model card](https://huggingface.co/microsoft/Phi-3.5-mini-instruct).

## Accuracy by sport, task and difficulty

All values below use normalized scoring. The aggregate CSV also gives strict
counts, invalid rates by count and denominator, and Wilson intervals per
group. The JSON adds paired intervals and telemetry. [CSV](results/v1.1/comparison.csv) ·
[JSON](results/v1.1/comparison.json).

| Sport | Qwen | Phi |
| --- | ---: | ---: |
| Baseball | 21/30 | 22/30 |
| American football | 20/30 | 21/30 |
| Cricket | 20/30 | 21/30 |
| Soccer | 20/30 | 21/30 |

| Task or difficulty | Qwen | Phi |
| --- | ---: | ---: |
| Direct lookup | 32/32 | 32/32 |
| Two-cell addition | 25/32 | 31/32 |
| Two-team comparison | 21/28 | 19/28 |
| Multi-step arithmetic | 3/28 | 3/28 |
| Numerical reasoning (addition and multi-step) | 28/60 | 34/60 |
| Easy | 32/32 | 32/32 |
| Medium | 46/60 | 50/60 |
| Hard | 3/28 | 3/28 |

![Model accuracy by task](results/v1.1/model_accuracy_by_category.png)

Phi answered six additional addition items and every addition item Qwen got
right. Its lead on that template was +18.8 points (descriptive paired interval
+6.25 to +31.25 points). The normalized sport gap was one question in each
sport. These fixed-sample results show a clearer task difference than sport
difference. Intervals are descriptive under item-resampling assumptions.
Repeated templates, small subgroups and several comparisons limit
generalization. [Accuracy by sport](results/v1.1/model_accuracy_by_sport.png).

## Runtime and resource measurements

| Model | Measured requests | Client p50 | Client p95 | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5 3B | 120 | 171 ms | 217 ms | 16,375 | 315 |
| Phi-3.5 Mini | 120 | 245 ms | 577 ms | 18,050 | 414 |

The first request took 1.68 seconds for Qwen and 3.29 seconds for Phi.
The measurements include model startup when it occurred. There is one
sequential run per model under this condition. Token totals are
runtime-reported and use different tokenizers. Tool calls were zero by
design. USD cost, power use, and amortization are unobserved. [Latency figure](results/v1.1/model_latency.png).

## Arithmetic investigation

All 28 Qwen multi-step replies in the fixed run were valid numbers and none
reached the generation cap. Qwen emitted at most four tokens per response
and 69 tokens total on those items. The output-only instruction is consistent
with the very short replies. The output length cannot reveal internal
reasoning. Independent reconstruction confirmed the tables and arithmetic
targets. Six of the 25 wrong answers matched the gap on the first metric
alone, and five matched the absolute difference within the first team alone.
These overlapping matches are candidate error patterns, rather than evidence
of how the model computed an answer.

In the separate **exploratory** run, Qwen was asked to return two signed
intermediate values and a final value as three JSON integers. The token cap
increased from 32 to 96. The same 28 items generated 268 output tokens. Seven
replies matched the requested array format, two had a correct final value,
and one got all three values right. None hit the cap. The change did not
improve observed final-answer accuracy and introduced a format-compliance
problem. Because the prompt and cap changed together and format error was
common, this probe does not isolate the effect of intermediate computation.
Evidence ablation was outside the completed experiments. [Probe aggregate](results/v1.1/arithmetic.json).

## Implications for model selection

A future selector can combine task-level correctness, format-validity rates
and observed latency. The addition advantage and Qwen’s faster local latency
show why a single global rank would discard useful trade-offs. The shared
multi-step failure suggests evaluating a deterministic calculator path or
additional models before routing those tasks to either checkpoint. The 120
items and two small local checkpoints cannot establish general model
superiority. The handoff extends the existing evaluation interface. [Integration contract](TONY_INTEGRATION_HANDOFF.md).

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
Soccer data and the figure logo are from StatsBomb Open Data. [Source terms](https://github.com/statsbomb/open-data#terms--conditions).
