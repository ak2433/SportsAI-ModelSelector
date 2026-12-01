# Research methodology

The release measures how accurately a model can read compact evidence from
sports data and apply repeatable operations. The evidence is supplied for
every item. The study estimates table-reading and arithmetic behavior under
a fixed prompt, with separate measures for output-format compliance and
runtime. It provides a baseline for future model comparisons.

## Source inclusion

| Sport | Input scope for the benchmark | Evidence columns |
| --- | --- | --- |
| Baseball | Retrosheet MLB regular season games with matching game information | Hits (sum of single, double, triple and home-run flags), walks (recorded walk flag, including intentional walks) |
| American football | nflverse NFL regular season games, both teams with eligible play rows | Rows explicitly classified `pass` and `run` for the team's possession |
| Cricket | Cricsheet `T20` matches, first two innings and one batting innings per team, with consistent run sums | Batter runs and extras |
| Soccer | StatsBomb Open Data matches with matching metadata and both teams represented in regulation halves | StatsBomb `Shot` event counts in periods 1 and 2 |

The candidate window is 2018–2024 inclusive. The NFL filter uses season
rather than calendar year, so a January game can belong to the previous
season. Soccer extra time and shootouts and cricket super overs are outside
the evidence window. NFL classifications come from `play_type`, so the
counts are source-defined plays. The data audit records the wider local
coverage, key checks, date and season bounds, missing-value rates, and
unmatched child records. [Audit](DATA_VALIDATION.md).

## Fixed selection and ground truth

The default build uses one question per eligible match and 30 matches per
sport. It orders candidate keys by the SHA-256 of the canonical JSON
encoding of seed `4900`, sport, and the match ID/date/competition tuple,
with the tuple as a tie-breaker. It then cycles through four task templates.
The target statistic and named team rotate on the relevant templates, and
teams appear in deterministic name order. The benchmark has 32 retrieval,
32 calculation, 28 filtering and 28 multi-step items. Each source is
identified by the SHA-256 of the normalized Parquet inputs. The generated
record ID identifies sport, match and category. The private references
point to the source query and match ID. [Release lock](results/v1.0/benchmark_lock.json).

| Category | Difficulty | Operation |
| --- | --- | --- |
| Retrieval | Easy | Locate one specified team/metric cell |
| Calculation | Medium | Add both teams' counts for a specified metric |
| Filtering | Medium | Identify the team with the larger count for a specified metric, with an explicit tie option |
| Multi-step | Hard | Compute a signed difference for each team, then take the absolute difference between them |

The source SQL computes the two independent evidence columns per team.
Integer arithmetic or a three-way comparison produces one reference
answer. All numeric references are exact counts with absolute tolerance
zero. MC answers have three unique choices and one reference label. The
inference command reads only the public file and sends evidence, question
and options. The evaluator checks question/reference IDs and fingerprint
before scoring. Cell values visible on retrieval items are expected
evidence. The derived answer and all scoring metadata live in the private file.

## Inference and metrics

One installed checkpoint, `qwen2.5:3b`, ran sequentially through Ollama's
local generation API. Prompt version `sportsai-evidence-prompt-v1` asks
for a single number or answer letter. Temperature is 0, seed 4900, context
size 2,048, generation cap 32 tokens, and request timeout 90 seconds.
There are no tools. The four Retrosheet pilot questions recur in the
full benchmark. The full run records one response per item and can include
warm model and prefix-cache effects.

Primary accuracy is correct divided by all scoreable questions. Missing
and malformed responses are unsuccessful at that denominator. Exclusions
require a reason and reduce the denominator. The numeric and choice
parsers accept surrounding whitespace, and choice parsing accepts lowercase
letters. Extra punctuation or text is invalid for choice answers. The
framework also accepts configured exact/categorical strings, explicit
aliases, and absolute numeric tolerances.

Client latency is measured from before request construction through reading
and decoding the complete HTTP response. Nearest-rank p50 and p95 summarize
observed requests. Input and output token counts come from Ollama's response
fields and can reflect runtime caching behavior. No USD cost, electricity
use, or hardware amortization was measured.

## Limits on interpretation

The balanced sports split measures the selected subset of available matches.
Templates repeat, entities and target values differ by sport, and task
difficulty is defined by operations. The 120 items do not estimate open-ended
sports QA, information retrieval, video reasoning, or expert decision quality.
Format and reasoning affect strict-choice accuracy jointly. Running a single
model on a single machine does not identify the best model for a router.
Observed latency describes this local session and can vary across machines,
runtime versions, warm-up state and workloads. No model comparison or
population inference was attempted.

## v1.1 dual scoring and matched comparison

The v1.0 sections above describe the original baseline. A separate verifier
reads selected Parquet rows, pins the inputs against the published benchmark
lock, and reconstructs the evidence and labels independently of generator SQL.
It checks identifiers, scope, task wording, operational difficulty, metric
columns, choices, answer types, tolerances, and model-facing prompt fields.
The verification completed with the same benchmark version and fingerprint.

Strict scoring remains `sportsai-scoring-v1`, including its accepted case
and whitespace handling. Normalized scoring is
`sportsai-scoring-v1.1-normalized`. It preserves the denominator and compares
one parsed answer with the reference. The policy was prompted by examining
v1.0 Qwen responses and applied to both models.

| Answer type | Normalized policy |
| --- | --- |
| Choice | Accept one offered ASCII letter, case-insensitive, with surrounding whitespace, one matched pair of parentheses, brackets, or quotes, and optional terminal period or exclamation mark. A bare single-letter list marker such as `B)` is also accepted. Reject answer prefixes, repeated or competing labels, extra prose and unlisted choices. |
| Numeric | Parse one finite decimal or scientific numeral. Accept one matched wrapper, a terminal exclamation mark, and the Unicode minus sign. Compare using the declared absolute tolerance. A unit is accepted only as a whitespace-separated suffix explicitly allowlisted by the item, case-insensitively, with no conversion. The locked v1.0 items have no unit allowlists. Reject competing numerals, grouping separators, unsupported units and percentages. |
| Exact or categorical | Preserve already-correct answers. Accept boundary whitespace and the same matched wrapper or terminal punctuation before the existing exact or categorical alias checks. Categorical matching uses the repository's case folding and whitespace rules. |

For the fixed comparison, rerun both models on the same benchmark using
the locked request protocol. Separate normalized correctness from response
compliance. Mark invalid and missing answers unsuccessful and track each
status. Reuse the same model-side measurements for both scoring policies.

Use Wilson 95% intervals for descriptive accuracy and a paired 95%
percentile bootstrap for the second-model-minus-first accuracy gap. Sample
matched questions within each sport, preserving subgroup sport counts, with
10,000 resamples and seed 4900. These intervals describe item-level
uncertainty under a resampling model. They do not account for repeated
templates, choice of checkpoint, or repeated runs. Lookup at ceiling has no
observed paired disagreements, which yields a degenerate resampled gap.
The descriptive subgroup intervals are unadjusted for multiple comparisons.

The arithmetic probe keeps the original benchmark and evidence and evaluates
the same 28 multi-step questions with a separate system instruction and
output cap. It asks for three integers and validates intermediate and final
values independently. Its outcomes are exploratory. [v1.1 results](RESULTS_V1_1.md).
