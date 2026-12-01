# Phase 4 execution and scoring

The new adapter joins a validated question to its existing selector record,
checks backend eligibility, saves the dispatch state, captures the response
and telemetry, and applies both scoring policies. Tony's ranking code,
the 16-question subset, and the earlier 120-question inference runs are
preserved.

## What the real checks established

| Path | Questions | Executed answers | Strict | Normalized |
| --- | ---: | ---: | ---: | ---: |
| Actual selector + no-cost hosted preflight | 16 | 0 | Unmeasured | Unmeasured |
| Actual Ollama Qwen control on the same subset | 16 | 16 | 10/16 (62.5%) | 11/16 (68.8%) |
| Offline selector + marked fixture receipt | 1 synthetic item | 0 real | 1/1 fixture | 1/1 fixture |

The selector repeated all 16 original IDs, prompt hashes and decisions.
With the tested explicit task labels, 12 simple items selected
`z-ai/glm-5.3` and four multi-step items selected
`anthropic/claude-fable-5.2`. The saved selection pass had a median time of
about 48 ms including Python process startup. Its decisions demonstrate the
configured policy, with automatic task labeling outside the test.

On December 1, the unauthenticated public model catalog listed positive
prompt and completion rates for both exact IDs, and no `:free` entry
for either model. Neither the prototype's adjacent key file nor the
`OPENROUTER_API_KEY` environment variable was present. All 16 requests
were recorded as configuration blocks before generation. No hosted
response, end-to-end latency, token usage, or cost was measured. Free
catalog entries have distinct model IDs. The adapter sends only the exact
selected free ID and supplies no fallback models. [Hosted preflight report](results/v1.3/hosted_preflight.json) ·
[OpenRouter model catalog](https://openrouter.ai/api/v1/models) ·
[OpenRouter free variants](https://openrouter.ai/docs/guides/routing/model-variants/free).

### Local control

All 16 local requests were served as `qwen2.5:3b` by Ollama 0.40.16.
The observed model digest was
`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.
The run used the pinned evidence and fixed generation protocol, temperature
0, seed 4900, context 2,048 and 32 new tokens. A four-request batch was
followed by a resume that dispatched the remaining 12. The checkpoint
retains the prototype choice as context and records the local requested
and served identity separately.

| Group | Normalized correct |
| --- | ---: |
| Baseball | 3/4 |
| American football | 2/4 |
| Cricket | 3/4 |
| Soccer | 3/4 |
| Direct lookup | 4/4 |
| Two-cell addition | 3/4 |
| Two-team comparison | 4/4 |
| Multi-step arithmetic | 0/4 |

One Qwen choice with punctuation moved from strict invalid to normalized
correct. All 16 responses were parseable under normalization, with five
incorrect answers. Runtime telemetry recorded **2,196 input tokens** and
**44 output tokens**, with client p50 **193 ms** and nearest-rank p95
**2,278 ms**. With 16 items, p95 is the maximum. That request was the
first one and included 2,105 ms of reported model loading. Monetary cost
was unobserved. The timing is local control execution time. Per-item
records keep selection time separate, and the hosted sum of the measured
selection and execution stages remains null for blocked rows. The stage
sum omits any scheduling gap between the two commands and scoring time.

All 16 raw Qwen responses matched the earlier Qwen run on these exact items.
On the same 16 items, the saved Phase 2 Qwen scores are 10/16 strict and
11/16 normalized, and the saved Phi scores are 11/16 in both modes.
The separate 120-item comparison remains the primary research result.
There is no live routed accuracy result to compare with the control.
[Local control summary](results/v1.3/local_qwen_control.json) ·
[Original findings](RESULTS_V1_1.md).

## Reproduce or resume

Run from `Sports Analytics/` with the documented Python environment.

```bash
BASE=benchmarks/results/research-v1
PHASE=benchmarks/results/research-v1.3
SELECT=benchmarks/results/research-v1.2/router/selection.json

# Use a separate output when replaying selection so existing checkpoints keep their selection fingerprint.
python -m benchmarks.research.router_bridge select \
  --questions "$BASE/benchmark/questions.json" --out "$PHASE/selection-replay"
python -m benchmarks.research.routed_execution fixture-demo --out "$PHASE/fixture"
```

**Hosted preflight and permitted live run.** The following command records
the current blocks. If Tony later configures an explicit, catalog-listed
zero-price `:free` candidate and authorized key, the same command can
dispatch that exact selection. Use a new selection and checkpoint for a
changed candidate set or authorization after a terminal block.

```bash
python -m benchmarks.research.routed_execution execute \
  --benchmark "$BASE/benchmark" --selection "$SELECT" \
  --backend openrouter-free --execution "$PHASE/hosted.json" \
  --out "$PHASE/hosted-report"
```

**Local control and resume.** Start Ollama and check that the model appears
in `ollama list`. For a fresh verification, use a new checkpoint and output
directory. Add `--max-requests 4` for a bounded first batch, then repeat
with the same selection, output path, model and timeout.

```bash
python -m benchmarks.research.routed_execution execute \
  --benchmark "$BASE/benchmark" --selection "$SELECT" \
  --backend ollama-control --model qwen2.5:3b \
  --execution "$PHASE/local-qwen.json" --out "$PHASE/local-qwen-report"
```

Each dispatch is saved as started before contacting the provider. A
completed, failed or blocked item is terminal in that file. If the process
stops while a request is in flight, resuming marks the item
`interrupted_unknown` and leaves it for manual reconciliation. It will
dispatch only new items. This prevents automatic duplicate dispatch, at
the cost of leaving an unknown provider outcome unresolved. A new checkpoint
is needed for a deliberately authorized retry.

**Offline re-score and summary.** This reads saved responses and data,
creates `summary.json` and `per_question.json`, and starts no model:

```bash
python -m benchmarks.research.routed_execution summarize \
  --benchmark "$BASE/benchmark" --selection "$SELECT" \
  --execution "$PHASE/local-qwen.json" --out "$PHASE/replay"
```

Complete raw responses, parsed answers, two score statuses, selected and
served IDs, errors and per-request measurements stay in ignored local
outputs. The shared report publishes aggregates. The fixture follows its
own synthetic scope and requires only the checked-in selector snapshot
and Python's standard library on a POSIX system.

## Handoff and reliability

Tony can keep the ranking algorithm and add an explicit, eligible
`:free` candidate to the configured candidate set, then provide an
authorized OpenRouter key through the environment. Confirm the exact
requested and returned model IDs. If the team needs the current selected
paid IDs, that is a separate decision requiring explicit budget
authorization and a separately reviewed paid backend. An alternative is
an explicit local candidate map and a new route-policy experiment.
Automatic labeling still needs the saved classifier checkpoint.

The tests cover real CLI selection, zero-price gating, mocked hosted
success, response identity, missing model and credentials, invalid
provider data, endpoint failure, timeouts, absent token/cost telemetry,
checkpoint preservation and interrupted dispatch. Runtime failures and
scorer-format failures are separately marked. Fixture tests provide
software evidence about the connection and its failure handling.

Verification passed 32 benchmark and integration tests, eight statistics
tests, compilation, and strict validation of seven legacy benchmark cases.
Both Phase 4 reports and per-question files replayed byte for byte. The
standard-library fixture ran twice from a clean code-only export. The
meeting commands passed with chart-file checks in place of opening the
viewer.
