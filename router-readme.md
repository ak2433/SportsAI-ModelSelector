# Prompt router

A DistilBERT classifier labels a prompt, then the router picks an OpenRouter model for that task from current benchmark scores and price.

Complex prompts go to the highest-scoring candidate. Simple prompts go to the cheapest candidate that scores at least 80% of the best. If the classifier is unsure, every prompt is ranked on general intelligence.

## Setup

Install the classifier dependencies from `router/requirements.txt` (torch, transformers, datasets, scikit-learn, pandas, pyarrow). `route.py --send` also needs `requests`.

Put an OpenRouter key in `benchmark-fetcher/.env` (or export it). The public model list does not need a key. OpenRouter's own evals do.

```
OPENROUTER_API_KEY=sk-or-v1-...
```

Refresh scores, train the classifiers, then route:

```bash
cd benchmark-fetcher && python fetch.py
cd ../router
python train_distilbert.py                  # 10 task categories
python train_distilbert.py --target Type    # optional Simple / Complex
python route.py --text "Which NFL team had the best red-zone efficiency in 2025?"
python route.py --text "..." --send
```

Once a day is enough for `fetch.py`. The Data API allows 30 requests a minute per key and 500 a day per account. The model list is public and is not counted against that.

Skip the classifiers when you already know the labels:

```bash
python route.py --text "..." --category Coding --type Simple
```

`--category` must be one of the ten names below. `--type` is `Simple` or `Complex`.

## What a run prints

Each candidate's score (0 to 1), blended price per million tokens, and which signals it was scored on. `->` marks the pick.

```
category Coding (1.00)  type Simple
weights  aa.coding_index=0.5, da.models.codecategories=0.3, aa.intelligence_index=0.2
   0.984  $ 16.000/M  anthropic/claude-fable-5.2
-> 0.801  $  0.402/M  z-ai/glm-5.3
route to z-ai/glm-5.3
```

From the checks run against the 2026-11-16 model list:

| Prompt | Choice | Blended price |
|---|---|---|
| Coding, Complex | `anthropic/claude-fable-5.2` | about $16 / M tokens |
| Coding, Simple | `z-ai/glm-5.3` | about $0.40 / M tokens |
| Data manipulation, Simple | `z-ai/glm-5.3` | about $0.40 / M tokens |
| Problem solving, Complex | `anthropic/claude-fable-5.2` | about $16 / M tokens |
| Writing, Simple | `google/gemini-4-hydrogen` | about $3 / M tokens |

`--send` posts the prompt to the chosen model through `https://openrouter.ai/api/v1/chat/completions` and prints the answer, latency, and reported cost.

## Files

| File | Role |
|---|---|
| `benchmark-fetcher/fetch.py` | Downloads scores and writes the JSON below |
| `benchmark-fetcher/models.json` | Public `/api/v1/models` snapshot: chat id, price, Artificial Analysis, Design Arena |
| `benchmark-fetcher/openrouter-evals.json` | GPQA, tau-bench, and web-search rows. Written only when a key is present |
| `benchmark-fetcher/artificial-analysis.json` | Older dump from `/api/v1/benchmarks?source=artificial-analysis`. The router does not read it |
| `router/routing_config.py` | Candidates, per-category weights, thresholds |
| `router/route.py` | Classify, score, pick, optionally send |
| `router/predict.py` | Load a saved DistilBERT checkpoint and label one prompt |
| `router/train_distilbert.py` | Fine-tune DistilBERT on `Category` or `Type` |
| `router/data.py` | Load `Prompt-Engineering.parquet` and make a stratified split |
| `router/training-data/Prompt-Engineering.parquet` | Labeled prompts |
| `router/outputs/distilbert-category` | Category checkpoint (gitignored, created by training) |
| `router/outputs/distilbert-type` | Optional Simple/Complex checkpoint |

## Classifier

`distilbert-base-uncased`, max length 512, 4 epochs, class-weighted cross-entropy, best checkpoint by macro F1. Splits are 80/10/10, stratified, seed 42.

`Category` is the default target (10 classes). `Type` is a second model with the same entry point.

Counts in the training parquet:

| Category | Prompts |
|---|---|
| Coding | 336 |
| Open ended QA | 191 |
| Writing | 106 |
| Problem solving | 86 |
| Text Summarization | 82 |
| Classification | 67 |
| Logical Reasoning | 45 |
| Language Translation | 32 |
| Roleplaying | 30 |
| Data manipulation | 26 |

Type: Simple 521, Complex 479.

If `router/outputs/distilbert-type` does not exist and you do not pass `--type`, every prompt is treated as Complex (`DEFAULT_TYPE` in `routing_config.py`).

Category confidence below `MIN_CONFIDENCE` (0.6) drops the category weights and uses general intelligence only. An unknown category does the same.

## Where the scores come from

OpenRouter's quality data is `GET https://openrouter.ai/api/v1/benchmarks`, plus the `benchmarks` object already embedded in `GET https://openrouter.ai/api/v1/models`. The router uses the model list, because each row already has the chat id, price, Artificial Analysis indexes, and Design Arena Elo. Benchmark rows use dated permaslugs such as `anthropic/claude-opus-5.5-20260921`; the model list maps those to chat ids such as `anthropic/claude-opus-5.5` through `canonical_slug`.

Three sources:

**Artificial Analysis** (`artificial_analysis` on each model). Composite indexes, not the underlying tests. Any index can be null. Higher is better.

- `intelligence_index` — general capability
- `coding_index` — coding
- `agentic_index` — agents

**Design Arena** (`design_arena`, a list). Head-to-head Elo and win rate, not language-eval accuracy. Arenas are `models`, `builders`, and `agents`. Categories include `codecategories`, `uicomponent`, `gamedev`, `3d`, `dataviz`, `website`, `svg`, and agent tasks such as `spreadsheet` and `fullstack`.

**OpenRouter's own evals** (`source=openrouter`, needs a key). One row per model per benchmark, using that model's best published configuration.

- `gpqa_diamond` — graduate-level science questions. Field: `accuracy`
- `tau_bench_verified_airline` — tool-using airline tasks. Field: `accuracy`
- `search_browsecomp`, `search_hle`, `search_dsqa` — web search, strict accuracy
- `search_widesearch` — web search, item-weighted F1 (`primary_metric` is `f1_by_item`, score is `primary_score`)

Search rows also carry task count, cost and latency per task, search engine, and surface (`server-tool` or `plugin`). The router only reads the score.

Signal names inside the router:

| Name | Score |
|---|---|
| `aa.intelligence_index`, `aa.coding_index`, `aa.agentic_index` | Artificial Analysis |
| `da.<arena>.<category>` | Design Arena Elo, for example `da.models.codecategories` |
| `or.<benchmark_type>` | OpenRouter eval, for example `or.gpqa_diamond` |

The rest of OpenRouter's Data API is usage, not quality: daily token rankings, app rankings, and a 7-day task mix. The router does not use those.

Docs: [List Benchmarks](https://openrouter.ai/docs/api/api-reference/benchmarks/list-benchmarks), [Data API](https://openrouter.ai/docs/cookbook/administration/data-api). The data is CC BY 4.0. Republishing it should keep the citation string in each response's `meta`.

## How a model is scored

1. Each signal is min-max scaled to 0–1 across every model in `models.json` that reports it (not just the candidates). A signal with only one value becomes 1.0.
2. The category's weights are applied. Weights are relative. A model missing a signal is scored on the signals it does have, with those weights renormalized. A model that has none of them falls back to `aa.intelligence_index`.
3. Candidates missing from `models.json`, or with no usable price, are skipped with a warning.
4. Complex: take the top score. Simple: among models at or above `SIMPLE_MARGIN` (0.8) times the top score, take the cheapest.

Price is a blend of the per-token rates, assuming about three input tokens per output token:

```
0.75 * prompt_price + 0.25 * completion_price
```

The printed `$ / M` figure is that blend times one million. Negative or missing prices are ignored.

## Category weights

Edit these in `router/routing_config.py`.

| Category | Signals | Why |
|---|---|---|
| Coding | coding 0.5, Design Arena code Elo 0.3, intelligence 0.2 | Direct coding scores exist |
| Data manipulation | coding 0.4, agentic 0.2, spreadsheet Elo 0.2, intelligence 0.2 | Mix of code, tools, and tables |
| Problem solving, Logical Reasoning | intelligence 0.7, GPQA 0.3 | Closest thing to hard reasoning |
| Open ended QA, Classification | intelligence 1.0 | No tighter public benchmark |
| Writing, Text Summarization, Language Translation, Roleplaying | intelligence 1.0 | OpenRouter publishes no score for these |

OpenRouter has nothing that measures writing, summarization, translation, or roleplay. Those four stay on general intelligence until you add your own scores. A small eval (a few dozen of the labeled prompts per category, scored with the code in `benchmarks/evaluation`) would replace `GENERAL` for them. Usage share from `GET /api/v1/classifications/task` is another tie-break, but it measures popularity, not quality.

## Candidates

Ten chat ids, strongest and most expensive first. Change the list in `routing_config.py`. `:batch` and `:free` variants are separate models and are not included.

- `anthropic/claude-fable-5.2`
- `anthropic/claude-opus-5.5`
- `google/gemini-4-carbon`
- `openai/gpt-6.1-sol`
- `anthropic/claude-sonnet-5.5`
- `google/gemini-4-hydrogen`
- `moonshotai/kimi-k3.1-pro`
- `anthropic/claude-haiku-5.5`
- `z-ai/glm-5.3`
- `z-ai/glm-5.3-flash`

## Known gap

A model with a missing score is ranked only on what it has. Many newer models have no Artificial Analysis coding or agentic index yet. On Data manipulation, a model that only has intelligence can rank above one that has a real but weaker spreadsheet score, because the missing pieces are dropped instead of penalized. If that ranking looks wrong, raise the weight on `aa.intelligence_index` or stop using the sparse signal.
