# Threshold experiment

This folder measures the Simple-prompt threshold. It reads the router and does not change `SIMPLE_MARGIN`, `route.py`, or the bundled snapshot.

The live router stays at 80%. Results here are for interpretation only.

## What it tests

On Simple prompts, each threshold picks the cheapest model whose score is at least that fraction of the best model's score. The experiment:

1. Sends the same prompts to every model a threshold can choose.
2. Grades each answer pass or fail, with model names hidden.
3. Replays every threshold on the saved answers.
4. Chooses a threshold on the tune split only.
5. Checks that one threshold once on the holdout split.
6. Compares it with always-best, always-cheapest, and random.

The selection rule is in `protocol.json`: among thresholds no more than 5 pass-rate points below always-best, pick the cheapest.

## Run it

From `Router-Tool/`, using a Python that can read the prompt parquet:

```shell
python threshold-experiment/experiment.py prepare
python threshold-experiment/experiment.py analyze
```

`analyze` first writes `outputs/policy_preview.json`, which shows which model each threshold would pick. That step does not need answers.

Collection needs `OPENROUTER_API_KEY` in `benchmark-fetcher/.env` or the environment:

```shell
python threshold-experiment/experiment.py collect --split tune --limit 5
python threshold-experiment/experiment.py collect --split tune
python threshold-experiment/experiment.py grade-sheet
```

Fill the `grade` column with `pass` or `fail`, then:

```shell
python threshold-experiment/experiment.py import-grades threshold-experiment/outputs/grade_sheet.csv
python threshold-experiment/experiment.py collect --split holdout
python threshold-experiment/experiment.py analyze
```

Grade the holdout answers too before the final `analyze`. Do not change the chosen threshold after looking at holdout results.

## How to read the result

- `outputs/tune_curve.svg` plots tune-split pass rate against mean cost.
- `outputs/report.json` records the threshold chosen on tune, the holdout check, and the three baselines.
- `pass_rate_gap_95` is a paired bootstrap interval for holdout pass rate minus always-best. A threshold is supported only if that interval stays above -0.05.

This uses the dataset's Simple labels. It does not test classifier mistakes, Complex prompts, or sports questions.
