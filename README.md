# Prompt router

One DistilBERT classifies each prompt by category and complexity in a single pass. The router then ranks configured OpenRouter candidates. A **Complex** prompt gets the highest-scoring model; a **Simple** prompt gets the cheapest model scoring at least 80% of the highest score.

![Router architecture](Router-Tool/assets/router-diagram.png)

## Run it

From `Router-Tool/`:

```shell
python -m pip install -r router/requirements.txt
python benchmark-fetcher/fetch.py --metadata-only
python router/train_distilbert.py
python router/route.py --text "Write a SQL query for each team's home record."
```

`--metadata-only` keeps the bundled OpenRouter snapshot and refreshes the Hugging Face model cards. Training creates `router/outputs/distilbert-multitask`; the base model is downloaded if it isn't already cached. To inspect both predictions without ranking, run `python router/predict.py --text "..."`.

Pass one label to override that head, or pass both to skip DistilBERT entirely:

```shell
python router/route.py --text "..." --category Coding --type Simple
```

The CLI prints both labels and their confidence, the weights actually used, candidate scores and blended prices in USD per million tokens, and a final `route to <model>` line. Selection is local. Add `--send` to send the prompt to the selected model and print its response, elapsed time, and reported cost. Only `--send` needs `OPENROUTER_API_KEY` in the environment or `benchmark-fetcher/.env`.

## Classifier

`distilbert-base-uncased` has one shared encoder and two prediction heads: one for `Coding`, `Data manipulation`, `Problem solving`, `Logical Reasoning`, or `Other`, and one for `Simple` or `Complex`. The six remaining dataset categories (including Writing and Open ended QA) map to `Other`; those legacy labels are still accepted as CLI overrides. `Logic` is an alias for `Logical Reasoning`.

The training script makes one fixed, jointly stratified 80/10/10 split of the labeled Parquet, where every example has both labels. The encoder and both heads train together on the mean of two separately class-weighted cross-entropy losses. Defaults are four epochs and a 256-token limit (`--max-length` supports up to 512). The best checkpoint is selected by the average of both validation macro F1 scores. Per-head test reports print after training, and test metrics are saved as `test_metrics.json` alongside the checkpoint.

A category confidence below `0.6` uses the `Other` scoring policy. The complexity prediction still decides which selection rule applies. Older `distilbert-category` and `distilbert-type` checkpoints are not interchangeable with the joint model; retrain once, or supply both override flags.

## Ranking

The only benchmark inputs are the Artificial Analysis intelligence, coding, and agentic fields embedded in OpenRouter's `/api/v1/models` snapshot. Agentic is read when present but has no weight for now. Design Arena, GPQA, and other OpenRouter evals are ignored.

The ratios below are **coding : intelligence**:

- Coding: **3 : 1**
- Data manipulation: **1 : 1**
- Problem solving: **1 : 4**
- Logical Reasoning: **1 : 5**
- Other: **0 : 1**

`Other` uses intelligence as its only quality score, with no Hugging Face bonus. Simple prompts still use price to choose among candidates that meet the 80% intelligence-score floor.

Each index is min-max scaled across the full snapshot before applying those weights; a constant index scales to 1. For a category that needs both indexes, only priced candidates with both are ranked. If none have both, the entire pool falls back to intelligence, with a warning.

For Problem solving and Logical Reasoning only, a matching cached Hugging Face card with a reasoning flag adds `0.02` to the normalized weighted score. That bonus also applies when those categories fall back to intelligence-only scoring. Models without a matching card get no bonus; the other scraped fields (architecture, modalities, context and tool support) are informational. Routing does not query Hugging Face or the SQLite catalog.

Blended price per token is `0.75 × prompt_price + 0.25 × completion_price`. Candidates without a valid price are skipped. A Complex quality tie goes to the cheaper model; a Simple price tie goes to the higher-scoring model. The candidate list, weights, bonus and thresholds live in `router/routing_config.py`.

## Live vs. bundled benchmarks

[OpenRouter documents](https://openrouter.ai/docs/api/api-reference/benchmarks/list-benchmarks) that Artificial Analysis retired the coding and agentic indexes. The bundled snapshot still contains historical coding scores for two configured candidates. A live refresh can therefore change which models are eligible and trigger the intelligence-only fallback. To try the current feed without overwriting the bundled file:

```shell
python benchmark-fetcher/fetch.py --models benchmark-fetcher/models-live.json
python router/route.py --models benchmark-fetcher/models-live.json --text "..." --category Coding --type Simple
```

Use `--skip-hugging-face` to refresh only OpenRouter data. The older `artificial-analysis.json` export and any `openrouter-evals.json` are not routing inputs. Benchmark source: Artificial Analysis via OpenRouter.
