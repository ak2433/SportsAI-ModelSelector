# Supervisor demo

For the full team demonstration on December 8, including the actual selector, use the [meeting packet](DECEMBER_8_RESEARCH_MEETING.md).

Allow 5–10 minutes. Use the recorded model outputs for the comparison.
Commands are run from the release clone root with the researcher Python
environment active. Save time by using the published figures if the raw
local artifacts are unavailable.

## 1. Show the sports data and benchmark (2 minutes)

Open the [source audit](DATA_VALIDATION.md). Point out Retrosheet baseball
plays, nflverse American football plays, Cricsheet cricket deliveries,
and StatsBomb soccer events. The v1.1 verifier reconstructed all 120
questions, 30 per sport. The complete regenerated benchmark is local.

```bash
cd "Sports Analytics"
BASE=benchmarks/results/research-v1
NEXT=benchmarks/results/research-v1.1
python -c 'import json, sys; b=json.load(open(sys.argv[1])); print(b["version"], b["counts"])' \
  "$BASE/benchmark/questions.json"
```

## 2. Show actual model responses and deterministic scoring (2 minutes)

```bash
python - "$BASE" "$NEXT" <<'PY'
import json
from pathlib import Path
import sys

base, runs = map(Path, sys.argv[1:])
questions = json.loads((base / "benchmark/questions.json").read_text())["questions"]
refs = {r["id"]: r["answer"] for r in json.loads(
    (base / "benchmark/references.json").read_text())["references"]}
answers = {
    model: {r["id"]: r["raw_response"] for r in json.loads(
        (runs / model / "predictions.json").read_text())["predictions"]}
    for model in ("qwen", "phi")
}
for q in [questions[0], questions[3], next(
    q for q in questions if q["category"] == "filtering"
    and str(answers["qwen"][q["id"]]).strip().endswith(".")
)]:
    key = q["id"]
    print(q["evidence"], q["question"], q.get("options", {}), sep="\n")
    print("Expected:", refs[key], "Qwen:", repr(answers["qwen"][key]),
          "Phi:", repr(answers["phi"][key]), "\n")
PY
python -m benchmarks.research compare --benchmark "$BASE/benchmark" \
  --predictions "$NEXT/qwen/predictions.json" "$NEXT/phi/predictions.json" \
  --out "$NEXT/supervisor-replay"
```

The comparer prints Qwen **71 strict / 81 normalized** and Phi **85 strict /
85 normalized**, each out of 120. The punctuated answer demonstrates the
normalization change. The arithmetic example exposes cases where the
required value is recoverable from the evidence despite wrong answers.

## 3. Interpret the comparison and show the handoff (2–4 minutes)

Open the [accuracy-by-task figure](results/v1.1/model_accuracy_by_category.png).
Both models scored 32/32 on direct lookups and 3/28 on multi-step arithmetic.
Phi did better on two-cell addition (31/32 vs 25/32). The paired overall
interval includes zero. The [latency figure](results/v1.1/model_latency.png)
shows Qwen's faster observed responses.

Show the [aggregate JSON](results/v1.1/comparison.json) and explain that Tony
can join task scores, invalid rates and latency to a checkpoint digest. The
sample is evidence-assisted, uses repeated templates and two checkpoints,
and reflects one run per model on this host. More models and independently
designed tasks would be needed to evaluate a general routing policy.
[Full results and arithmetic probe](RESULTS_V1_1.md).

If running without the original data and predictions, execute the synthetic
software demo alongside the saved charts:

```bash
python -m benchmarks.research demo --out benchmarks/results/research-fixture
cat benchmarks/results/research-fixture/summary.md
```
