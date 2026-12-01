# Supervisor demo

Allow 5–10 minutes. Use the saved experiment for the research result and
the CLI to show that the workflow is reproducible.

## Start with the result (2 minutes)

Open the [results report](RESULTS.md) and its accuracy-by-task figure. Point
to 32/32 direct table lookups and 3/28 multi-step items. Explain that each
question supplies a small table derived from sports records. Strict
formatting affected the multiple-choice questions. The single model and
repeated templates limit the scope of the findings.

## Show the reproducible scorer (2 minutes)

From the repository root, using Python 3.12:

```bash
cd "Sports Analytics"
python -m benchmarks.research demo --out benchmarks/results/research-fixture
cat benchmarks/results/research-fixture/summary.md
```

The summary shows 1/2 correct for an intentionally synthetic fixture,
with per-question scores and resource fields available beside it. Open
`benchmarks/results/research-fixture/per_question.csv` to show the difference
between the submitted and expected answers.

## Show a real four-item run if the data and model are installed (3 minutes)

Run from the analytics directory. Use the same environment as the
[reproducibility guide](README.md).

```bash
DATA="/Users/oles_spodin/Desktop/SportsAI-ModelSelector-team/datasets"
RUN=benchmarks/results/supervisor-live
python -m benchmarks.research build --data-root "$DATA" --out "$RUN/benchmark" \
  --sport baseball --per-sport 4
python -m benchmarks.research run --questions "$RUN/benchmark/questions.json" \
  --out "$RUN/predictions.json" --model qwen2.5:3b
python -m benchmarks.research evaluate --benchmark "$RUN/benchmark" \
  --predictions "$RUN/predictions.json" --out "$RUN"
```

The build reports four baseball questions. The native runner prints one
progress line per response and the scorer prints the correct count. The
earlier pilot scored 3/4. Present the saved full-run figure if Ollama
is unavailable or loading takes too long.

## Finish with the handoff (1 minute)

Show the [data audit](DATA_VALIDATION.md) and
[aggregate JSON](results/v1.0/evaluation.json). Explain why file fingerprints,
benchmark identity, attempted counts and absent cost values matter before
the selector compares different models. The four evaluated sports each
have 30 questions. The historical benchmark cases remain available for
other research questions.
