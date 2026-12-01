# Model selector integration contract

A catalog or router can ingest `evaluation.json` as a versioned measurement
of model behavior. Read the record as one experiment on a specific benchmark
fingerprint. Retain `metadata` to preserve protocol details and keep
scoreable counts with every metric.

## Prediction input

Use JSONL with one object per line, a JSON array of those objects, or the
existing historical evaluator-style JSON bundle. The new scorer uses the
same core field names.

```json
{
  "metadata": {
    "model": "ollama/qwen2.5:3b",
    "benchmark_version": "sportsai-structured-v1.0",
    "benchmark_sha256": "<the benchmark fingerprint>",
    "run_kind": "external_submission"
  },
  "predictions": [
    {"id": "<question id>", "answer": "17", "latency_ms": 181.2,
     "input_tokens": 100, "output_tokens": 2, "tool_calls": 0, "cost_usd": null}
  ]
}
```

For JSONL and bare arrays pass `--model MODEL_ID`. Model identifiers are
caller-defined strings. For a catalog join, establish an explicit mapping
from provider, tag and checkpoint digest to the catalog key. The native
runner emits the installed Ollama tag in `model`, with separate `provider`
and `model_digest` fields in metadata. Supplied model and fingerprint values
must agree with the selected run and benchmark.

Each row requires a known unique `id` and an `answer` key. Numbers can be
numeric scalars or number strings. Choice answers use the option letter.
`answer: null` is a missing response. Set a nonempty `error` with a null
answer to mark a failed request as invalid. Omit rows for unattempted questions.
Telemetry is optional. Latency is milliseconds, token and tool counts are
nonnegative integers, and cost is nonnegative USD. Use null or omit a field
when the measurement is unavailable.

## Evaluation output

- `version` identifies the scoring schema. `benchmark_version` identifies
  the benchmark family. `benchmark_sha256` identifies the exact questions,
  evidence and underlying snapshot metadata. Compare like fingerprints and
  prompt protocols.
- `overall` and `groups.sport`, `groups.category`, `groups.difficulty`
  contain denominator, correct, attempted, valid, invalid, missing and
  excluded counts. Accuracy is correct divided by all scoreable questions.
  Excluded questions have explicit reasons in local per-question output.
- Telemetry objects hold `n`, `sum` and `mean`. Latency adds nearest-rank
  `p50` and `p95`. When no values are observed, `n=0` and statistics are
  null. A partial sum represents measured entries only.
- `benchmark_kind` and `metadata.run_kind` identify the benchmark and
  declared run type. Use the release experiment provenance when deciding which
  measurements to admit. Arbitrary submissions can declare any run kind.

Example with the actual aggregate from the repository root:

```bash
python -c 'import json; d=json.load(open("docs/research/results/v1.0/evaluation.json")); print(d["model"], d["groups"]["category"]["multi_step"]["accuracy"])'
```

A router can group historical measurements by task and compare quality and
latency once there are comparable models. Keep sample size and benchmark
identity alongside the numeric score.
