---
name: Close Recommendation Loop
overview: "Ship a class demo you can actually show: type a sports AI task, get depth/width/latency scores, then a cost-aware Hugging Face model pick plus an architecture hint. Use the catalog you already have; add scoring, matching, and a CLI — nothing else."
todos:
  - id: score-models
    content: "Add catalog/score.py: fill depth/width/context/agent/derived scores from fetched Hub metadata"
    status: pending
  - id: refresh-cli
    content: Add store.list_models and main.py refresh --limit N (fetch → score → upsert)
    status: pending
  - id: task-profiler
    content: Add task/profile.py with notes-based depth/width/modality/latency plus four demo sports tasks
    status: pending
  - id: matcher
    content: "Add catalog/match.py: filter by capacity + modality, rank smallest-that-fits, return top 3 with why"
    status: pending
  - id: recommend-demo
    content: Add main.py recommend CLI and a short README demo section
    status: pending
isProject: false
---

# Close the loop: task in, model out

## The idea

You are not building a sports chatbot, a SportQA benchmark suite, or a paper-scale router. You are building a **model selector**.

Someone describes a sports analytics job. The tool scores that job with your existing Width/Depth framework, then picks the **smallest Hugging Face model that can actually do it**, plus an architecture hint (small model, reasoning model, RAG, or multi-agent). That is the README’s “cost-optimal architecture” claim, shrunk to a demo you can run in one command.

That unsticks the project because the two halves you already started never meet:

- **Tasks** are scored in [notes/complexity_estimation_framework.md](notes/complexity_estimation_framework.md), but there is no task profiler in code.
- **Models** are fetched into nested documents in [catalog/fetch.py](catalog/fetch.py) and stored in [catalog/store.py](catalog/store.py), but `depth_score`, `context_score`, `agent_score`, and `derived_scores` stay `null`.
- [main.py](main.py) only lists Hub ids. There is no recommend path.

```mermaid
flowchart LR
  taskText[SportsTaskText] --> taskScore[TaskProfiler]
  hub[HuggingFaceHub] --> fetch[catalog/fetch.py]
  fetch --> modelScore[catalog/score.py]
  modelScore --> db[data/models.db]
  taskScore --> match[catalog/match.py]
  db --> match
  match --> rec[Recommendation]
```

## What you already have (do not rebuild)

- Nested model card schema and SQLite flatten/unflatten in [catalog/store.py](catalog/store.py)
- Hub metadata extraction: params, MoE vs dense, reasoning keywords, modalities, tools, context length in [catalog/fetch.py](catalog/fetch.py)
- Task rubric and architecture matrix in [notes/complexity_estimation_framework.md](notes/complexity_estimation_framework.md)
- Docker already runs `python main.py`

Leave fetch/store behavior mostly as-is. Add scoring and matching on top.

## Demo success criteria

From the repo root:

```powershell
python -m catalog.fetch
python main.py refresh --limit 30
python main.py recommend --task "Live in-game: recommend the next defensive alignment within seconds"
```

The recommend command prints JSON with:

- Task scores: depth 1–5, width 1–5, evidence modality, latency (`low` / `medium` / `high`)
- Architecture hint from the matrix (e.g. `standard_or_slm`, `deep_reasoning_model`, `frontier_plus_rag`, `multi_agent_system`)
- 1–3 catalog models that pass the match, ranked **smallest-that-fits** (cost proxy)
- A one-line why for each pick (which flags fired)

Four built-in demo tasks are enough. No UI, no leaderboard, no SportQA download, no Ollama chat.

## 1. Score models from metadata you already fetch

Add [catalog/score.py](catalog/score.py). Input: the document from `model_info_to_document`. Output: the same document with scores filled. Pure functions, no network, no SQLite.

**Depth capacity (highest matching tier, 1–5)** — invert the notes rubric onto model abilities:

- 5 Deep tree: `reasoning_mode` is true (thinking / CoT / reasoner keywords already collected in fetch)
- 4 Iterative loop: tools **and** context >= 32k
- 3 Linear chain: tools **or** context >= 8k **or** params roughly 7B+
- 2 Single-step: any instruct-sized / tool-capable model that did not hit 3+
- 1 Direct mapping: everything else

**Width capacity (checkbox analog, clamp 1–5)** — +1 per notes dimension, using Hub proxies from [notes/fetch-notes.txt](notes/fetch-notes.txt):

- Multi-domain: params >= 7B (or active params for MoE)
- Constraint density: `modalities.tools` or `modalities.code`
- Contextual noise: `context.max_tokens` >= 32k
- Perspective juggling: tools (multi-step / agent-style)
- Ambiguity: `reasoning_mode`

Also fill the existing score fields so the stored document is complete:

- `reasoning.depth_score` = depth capacity
- `modalities.modality_width_score` = width capacity
- `context.context_score` = 1–5 from context length buckets (8k / 16k / 32k / 128k / 1M)
- `agentic.agent_score` = 1–5 from tools + reasoning + long context
- `derived_scores.depth_capacity` / `width_capacity` / `overall_profile` (`fast_specialist`, `deep_reasoner`, `wide_generalist`, `deep_generalist`)

**Latency** stays out of SQLite for this slice. Compute a 1–5 proxy in the matcher from `parameters_total` (5 = smallest / fastest). High-latency-sensitivity tasks prefer higher latency scores among models that already meet depth/width.

Keep a `score_rationale` dict in memory for printing; do not add new DB columns unless matching becomes painful.

## 2. Refresh: Hub → score → SQLite

Add `list_models` query helpers in [catalog/store.py](catalog/store.py): `list_models(conn)` returning nested documents. No schema change.

Turn [main.py](main.py) into a small CLI:

- `python main.py refresh --limit 30` — `list_catalog_documents` → `score_document` → `upsert_model`
- Skip models with no `model` id; keep going if one Hub card is messy

`--limit 30` is the demo default (fetch downloads `config.json` per model, so keep it small).

## 3. Score the sports task

Add [task/profile.py](task/profile.py) (new package). This is README Part One, as a module, not dumped into `main.py`.

Keyword/heuristic profiler, same spirit as the notes:

- Depth: highest matching cue tier (direct / lookup / multi-hop / iterate / strategy)
- Width: +1 per dimension cue (multi-domain, constraints, noisy context, stakeholders, ambiguity)
- Modality: text / table / image / multimodal from cues like `box score`, `diagram`, `transcript`
- Latency: `live` / `real-time` / `in-game` → high; `batch` / `report` / `season` → low; else medium
- Architecture hint: the four-quadrant matrix already in the notes

Include `DEMO_TASKS` covering the four quadrants plus one live/high-latency example:

- Factual recall (low depth, low width)
- Box-score + injury report (low depth, high width / table)
- Live in-game call (high latency)
- Season roster optimization under cap + injuries (high depth, high width)

## 4. Match task to catalog

Add [catalog/match.py](catalog/match.py):

1. Filter: `depth_capacity >= task.depth` and `width_capacity >= task.width`
2. If the task needs image/audio/video, require that modality flag
3. If latency is high, rank remaining by **smallest params** (fastest proxy), else by closest depth then smallest params
4. Return top 3, each with a short why string

If nothing passes, return the closest 3 with `meets_requirements: false` so the demo never prints an empty failure.

Architecture hint is **independent** of which HF id you pick. The model list is “who can run this cheaply”; the hint is “how you should wrap them.” That matches the README without implementing RAG or multi-agent.

## 5. Recommend CLI and a README you can demo from

`python main.py recommend --task "..."` loads SQLite, profiles the task, matches, prints pretty JSON.

If the DB is empty, print a one-line nudge to run `refresh` first.

Update [README.md](README.md) to a short demo story: motivation in 1 paragraph, how to refresh, how to recommend, how scores map to the notes. Leave Part Three (RAG vs fine-tune) as future work.

## Out of scope (this is why you were stuck)

Do not do these until the loop above works:

- SportQA / SportReason evaluation
- Open LLM Leaderboard join
- Measuring real latency with Ollama/GPU
- FastAPI / UI
- Implementing RAG, fine-tuning, or multi-agent harnesses
- Scoring every text-generation model on the Hub

Those were stretching a class demo into a research program. After this slice, you have something to show; Part Three can be a second milestone if you still want it.

## Suggested implementation order

Do these in order and stop after each one still runs:

1. `catalog/score.py` + print one scored document from a hardcoded Qwen-like dict
2. `refresh` with `--limit 5`, then `python -m catalog.store` / `get_model` to confirm scores landed
3. `task/profile.py` on the four demo tasks (no catalog yet)
4. `match.py` against the 5 stored models
5. `recommend` CLI + README demo section
