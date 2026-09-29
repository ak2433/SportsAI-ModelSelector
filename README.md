# SportsAI-ModelSelector

A **research CLI** for a single question: given a task, which **open-weight** LLM is the best choice once quality and cost both count?

You describe the task (reasoning depth, breadth, modalities, latency). The tool scores open models from Hugging Face on those axes and recommends catalog entries that still fit, plus a high-level **architecture hint** (standard model, deep reasoner, RAG, or multi-agent). The hint is how to wrap the system. The model list is which checkpoint can run the task cheaply.

The current scores are an **uncalibrated metadata prior** (parameter thresholds, context length, tool and reasoning keywords). They are the baseline the study compares against, not a validated measure of fitness. The design for a stronger CLI — reproducible profiles, score rationales, a curated catalog, a quality–cost Pareto set, and a skill vector from public benchmarks — is in [.cursor/plans/optimal_open_llm_cli.plan.md](.cursor/plans/optimal_open_llm_cli.plan.md). That work is not built yet.

---

## What you can run today

| Step | What you get |
| --- | --- |
| **Catalog models** | Hub metadata (params, context, tools, reasoning keywords, modalities) for top downloaded text-generation models. |
| **Score models** | Metadata prior: depth capacity (1–5), width capacity (1–5), context and agent scores, and an overall profile. |
| **Profile a task** | Interactive questionnaire: depth, width, input types, latency. |
| **Recommend** | JSON with an architecture hint and up to three Hugging Face model IDs ranked for fit and, when latency is high, smaller size. |

`recommend --task` free-text profiling is not implemented. Leaderboard columns (`mmlu`, `gpqa`, `swe_bench`) exist on the SQLite row and stay empty.

---

## How it works

```mermaid
flowchart LR
  HF[Hugging Face Hub] --> fetch[catalog/fetch.py]
  fetch --> score[catalog/score.py]
  score --> db[(data/models.db)]
  user[Interactive survey] --> profile[task/survey.py]
  db --> match[catalog/match.py]
  profile --> match
  match --> out[JSON recommendation]
```

### 1. Fetch (`catalog/fetch.py`)

For each model, the fetcher builds a nested model card: architecture (size, MoE vs dense), reasoning flags, modalities (text, image, code, tools), context length from `config.json`, and agentic signals. No weights are downloaded.

### 2. Score (`catalog/score.py`)

The prior inverts the task rubric in [notes/complexity_estimation_framework.md](notes/complexity_estimation_framework.md) onto Hub metadata:

- **Depth capacity (1–5, highest tier wins):** reasoning keyword → tools plus long context → tools or 8k context or about 7B parameters → smaller instruct → baseline.
- **Width capacity (1–5, additive):** proxies for size, tools or code, long context, and reasoning, clamped to 1–5.
- **Derived profile:** `fast_specialist`, `deep_reasoner`, `wide_generalist`, or `deep_generalist` when depth or width is at least 4.

These integers are not the same units as a human depth rating. Matching still compares them directly; that assumption is what the plan’s study is meant to test.

### 3. Store (`catalog/store.py`)

Cards are flattened into SQLite (`data/models.db`) so `recommend` stays local after a refresh.

### 4. Task profile (`task/survey.py`)

The CLI asks a few questions and produces a `TaskProfile`: depth, width, modality needs, and latency (`low`, `medium`, `high`). Width is one 1–5 answer. The notes rubric is five checkboxes; the plan switches the survey to that checklist.

### 5. Match (`catalog/match.py`)

- **Filter:** `depth_capacity` and `width_capacity` must be at least the task depth and width. Requested image, audio, or video flags must match.
- **Rank:** high latency prefers smaller models among those that pass. Otherwise prefer the closest depth, then smaller size.
- **Fallback:** if nothing passes, return the three closest models with `meets_requirements: false`.

Context and agent scores are stored and not used in this ranker.

### Architecture hint vs model pick

- **Architecture hint** — how to wrap the system, from the depth/width matrix: `standard_or_slm`, `deep_reasoning_model`, `frontier_plus_rag`, `multi_agent_system`.
- **Recommendations** — Hugging Face model IDs from the local catalog.

---

## Quick start

Python 3.10+, from the repo root:

```powershell
pip install -r requirements.txt
python main.py refresh --limit 10
python main.py recommend
```

1. **`refresh`** — fetch, score, upsert into `data/models.db`. Needs the network. `--limit` is how many top-download models to ingest. Each model may download `config.json`.
2. **`recommend`** — questionnaire, then JSON with `architecture_hint` and `recommendations`.

Optional: `HF_TOKEN` for higher Hugging Face rate limits.

```powershell
python main.py --help
```

Docker:

```powershell
docker compose run --rm model-selector python main.py refresh --limit 10
docker compose run --rm -it model-selector python main.py recommend
```

---

## Example output

After `recommend`:

- **`task`** — depth, width, latency, and modality flags from the questionnaire.
- **`architecture_hint`** — for example `deep_reasoning_model` when depth is high and width is low.
- **`recommendations`** — `model`, `meets_requirements`, `why`, and stored capacity scores.

---

## Project layout

| Path | Role |
| --- | --- |
| `main.py` | CLI: `refresh`, `recommend` |
| `catalog/fetch.py` | Hub to model cards |
| `catalog/score.py` | Metadata prior |
| `catalog/store.py` | SQLite read/write |
| `catalog/match.py` | Task profile to ranked picks |
| `task/survey.py` | Interactive questionnaire |
| `notes/complexity_estimation_framework.md` | Depth/width rubric and matrix |
| `.cursor/plans/optimal_open_llm_cli.plan.md` | Next CLI and scoring work (not implemented) |
| `data/models.db` | Local catalog (gitignored) |

---

## Background

Sports tasks run from factual recall to multi-step tactics and multimodal evidence. The working claim is that the largest model is often the wrong default: a smaller instruct model, a reasoning model, or a different architecture (RAG, multi-agent) can match the task at lower cost. The width/depth split is the task language for that claim. Citations and the evaluation plan are in the plan file and [notes/reading-notes.txt](notes/reading-notes.txt).
