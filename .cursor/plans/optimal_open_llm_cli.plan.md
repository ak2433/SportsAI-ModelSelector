---
name: Optimal Open LLM CLI
overview: "Keep the catalog, heuristic depth/width prior, and refresh/recommend CLI. Center the project on a research CLI that recommends an open-weight LLM for a task under a cost budget. Do not implement the skill vector, Pareto ranking, or the new commands until this plan is picked up."
todos:
  - id: noninteractive-recommend
    content: "Add non-interactive recommend: --depth/--width/--latency/--needs-* flags, --profile JSON, --json, and a scorer version string in every result. Steps are in Start here."
    status: pending
  - id: checkbox-survey
    content: "Score task width as the five notes checkboxes (sum, clamp 1–5) and record the depth tier name, not only a gestalt 1–5"
    status: pending
  - id: score-rationale
    content: "Attach a rationale to every model score naming which rule fired (keywords, tools, context, parameter threshold)"
    status: pending
  - id: catalog-curation
    content: "Curate refresh (instruct-only, one row per family, license, max active params) and add list and show commands"
    status: pending
  - id: missing-metadata
    content: "Treat unknown context length as missing, not score 1; drop those rows from a strict match and report the drop count"
    status: pending
  - id: pareto-rank
    content: "Rank a Pareto set of predicted fitness vs active-parameter cost, and still print the three smallest models that clear the bar"
    status: pending
  - id: skill-vector
    content: "Join public skill scores into the empty mmlu/gpqa/swe_bench columns; fitness is a weighted sum; keep the hand ladder as depth_capacity_prior"
    status: pending
  - id: study-protocol
    content: "Freeze ~20 open instruct models and ~12 sports tasks; two raters on the checkbox rubric; compare prior rank vs skill-vector rank"
    status: pending
isProject: false
---

# Research CLI: optimal open LLM for a task

This plan records the design from the scoring review. The code in the repo is the baseline. Nothing in the todo list is implemented yet.

## Research question

Given a task, which open-weight model is optimal once quality and cost are both counted? The deliverable is a CLI a researcher can rerun. Optimal means optimal under a budget (smallest model that still fits, and the quality–cost Pareto set), not the single largest checkpoint.

Two answers stay separate, as they already do in `catalog/match.py` and `task/survey.py`:

- **Model pick** — which Hugging Face id to run.
- **Architecture hint** — how to wrap it: `standard_or_slm`, `deep_reasoning_model`, `frontier_plus_rag`, or `multi_agent_system`.

Depth 4–5 and high width are often inference procedures (tree search, retrieval, multi-agent), not a property of the weights. Tang et al. ([arXiv:2510.04311](https://arxiv.org/abs/2510.04311)) supports the architecture hint: single agents lose consistency as depth grows. That result does not raise `depth_capacity` on the checkpoint.

## What stays

Leave these in place until a todo below replaces a specific behavior.

| Path | Role |
| --- | --- |
| `catalog/fetch.py` | Hub metadata only: params, MoE active vs total, context from `config.json`, tool and reasoning keyword flags, modalities. No weights. |
| `catalog/store.py` | SQLite flatten/unflatten. Columns `mmlu`, `gpqa`, `swe_bench` stay null until the skill-vector todo. |
| `catalog/score.py` | Uncalibrated **metadata prior**. Highest-tier depth, additive width, context and agent buckets, derived profile. |
| `catalog/match.py` | Hard filter `depth_capacity >= task.depth` and `width_capacity >= task.width`, modality flags, then smallest-that-fits (high latency) or closest depth then size. Fallback closest three with `meets_requirements: false`. |
| `task/survey.py` | Interactive questionnaire and the four-quadrant architecture hint. |
| `main.py` | `refresh --limit N` and interactive `recommend`. |
| `notes/complexity_estimation_framework.md` | Task rubric. It is the hypothesis for task-side measurement, not proof that model integers use the same units. |
| Docker | `Dockerfile`, `docker-compose.yml`. CLI only. |

## Why the current scorer is only a prior

Do not treat `score_document` as fitness.

- Depth and width reuse the same bits. Reasoning sets depth to 5 and also adds width. Tools can add two width points and also raise depth. A card with tools, 32k context, a reasoning keyword, and 7B parameters maxes both axes, so the 2×2 profile collapses.
- Thresholds (7B, 1B, 8k, 32k, 128k, 1M) are round numbers, not a calibration study. Chinchilla (Hoffmann et al., [arXiv:2203.15556](https://arxiv.org/abs/2203.15556)) and distillation results (Hsieh et al., [arXiv:2305.02301](https://arxiv.org/abs/2305.02301)) say parameter count is a weak capability proxy. Use **active** parameters for MoE on both axes. Depth currently uses total parameters; width uses active parameters.
- Task depth (“how many dependent steps?”) and model depth (“card keyword or 7B with tools”) are different units. `model.depth >= task.depth` is an assumption to test.
- `_is_reasoning` substring-matches the card, tags, and chat template. That detects marketing language. Depth 5 in the notes is branch-and-prune search (Yao et al., [Tree of Thoughts](https://arxiv.org/abs/2305.10601)).
- A monotonic ladder is likely false. Shojaee et al. ([Illusion of Thinking](https://arxiv.org/abs/2506.06941)) find reasoning models hold on medium complexity and collapse as compositional depth grows.
- Missing `config.json` context becomes context score 1, which punishes incomplete cards.
- `refresh` takes the most-downloaded `text-generation` models, so the sample is quant forks, merges, and base checkpoints.
- `context_score` and `agent_score` are computed and then ignored by the matcher.
- The survey asks for one gestalt width. The notes ask for five checkboxes. The study needs the checkboxes.

## Start here

Implement the reproducible task profile first. Touch `task/survey.py` and `main.py` only. Leave `catalog/score.py`, `catalog/match.py`, and `catalog/fetch.py` alone in this slice. `match_models` already serializes the profile with `asdict`, and it filters on `profile.depth` and `profile.width`, so new fields show up in the JSON without a matcher change.

Stop when the same command twice prints the same JSON. The next slice after that is score rationales, not the skill vector.

### Why this slice, and why first

The study compares two rankings of the same tasks. That comparison is impossible while the only way to name a task is to retype a questionnaire, and while width is one gestalt number.

- A single global rating mixes separate constructs. Wood (1986, [doi:10.1016/0749-5978(86)90044-0](https://doi.org/10.1016/0749-5978(86)90044-0)) splits task complexity into component, coordinative, and dynamic complexity. Campbell (1988, [doi:10.5465/amr.1988.4306985](https://doi.org/10.5465/amr.1988.4306985)) reviews the same point: complexity is several dimensions, and a holistic score hides which dimension moved. The five checkboxes in `notes/complexity_estimation_framework.md` are those dimensions. Summing them is the instrument. A 1–5 “how wide is this?” prompt is not.
- Depth 5 is a procedure name, not only an integer. Yao et al. ([Tree of Thoughts](https://arxiv.org/abs/2305.10601)) define that end of the scale as branching search. Tang et al. ([arXiv:2510.04311](https://arxiv.org/abs/2510.04311)) find that this is where a single agent loses consistency and the architecture should change. `architecture_hint` already encodes that quadrant. Store the tier name (`direct_mapping`, `single_step`, `linear_chain`, `iterative_loop`, `deep_tree`) next to the integer so a later reader can see which procedure the hint came from. Keep passing the integer into `match_models`.
- RouterBench (Hu et al., [arXiv:2403.12031](https://arxiv.org/abs/2403.12031)) evaluates routers on a frozen set of tasks, each with recorded outcomes. RouteLLM (Ong et al., [arXiv:2406.18665](https://arxiv.org/abs/2406.18665)) trains on fixed queries. A result that cannot be regenerated is not a result. Flags plus the profile in the JSON are the frozen task.
- The class-to-model mapping only means something if the class is stable. The complexity-tier router in [arXiv:2312.11511](https://arxiv.org/abs/2312.11511) and AdaptiveLLM ([arXiv:2506.10525](https://arxiv.org/abs/2506.10525)) both label difficulty first, then assign a model. They also report that the mapping itself is the fragile part. Freeze the label format before changing the mapping in `catalog/score.py`.
- FLASK (Ye et al., [arXiv:2307.10928](https://arxiv.org/abs/2307.10928)) scores models on separate skills. The five booleans are the task-side weights for that later dot product. Collect them now, while fitness is still the metadata prior, so the skill-vector slice has something to weight.
- Do not retune the prior in the same change. Chinchilla (Hoffmann et al., [arXiv:2203.15556](https://arxiv.org/abs/2203.15556)) and Shojaee et al. ([Illusion of Thinking](https://arxiv.org/abs/2506.06941)) are reasons the ladder is a weak fitness measure. They are not reasons to edit it while the task label is still moving. A `scorer_version` string pins this prior so a later skill-vector rank can be diffed against this exact code.

Human agreement comes later, using the same checklist. [“Which LLM should I use?”](https://arxiv.org/abs/2402.01687) is the pattern: people rate fitness per task, and no model wins every task. That paper is an evaluation design, not a scoring function. Two raters are the study-protocol todo, after this CLI can record the checklist.

### How to implement it

**1. `task/survey.py` — one profile builder for the survey and the CLI**

Add constants the questionnaire and the flags both use:

- `DEPTH_TIERS`: `(direct_mapping, single_step, linear_chain, iterative_loop, deep_tree)` aligned with scores 1–5 in the notes.
- `WIDTH_FLAGS`: `multi_domain`, `constraint_density`, `contextual_noise`, `perspective`, `ambiguity`.

Add fields on `TaskProfile`:

- `depth_tier: str`
- one `bool` per width flag
- `width_source: str` — `checklist` when width was summed, `integer` when the caller passed a bare `--width`

Add `width_from_flags(...) -> int`: sum the five booleans, then clamp with `max(1, min(5, total))`. The notes set the floor at 1, so an all-clear checklist is width 1, not 0.

Add `make_task_profile(...)` that fills `depth_tier` from `DEPTH_TIERS[depth - 1]`, computes width when `width_source == "checklist"`, and returns the dataclass. `ask_task_profile` and `main.py` both call it. Do not build the dataclass in two places.

Change question 2 in `ask_task_profile` from one 1–5 prompt into five yes/no questions, using the wording already in the notes. Set `width_source="checklist"`. Question 1 stays a 1–5 tier choice; set `depth_tier` from that choice. Questions 3 and 4 (modalities, latency) stay as they are.

**2. `main.py` — build that profile without `input()`**

On the `recommend` subparser, add:

- `--depth` (int, 1–5)
- `--width` (int, 1–5), optional when the checklist flags are present
- `--latency` with choices `low`, `medium`, `high`
- five `store_true` checklist flags: `--multi-domain`, `--constraint-density`, `--contextual-noise`, `--perspective`, `--ambiguity`
- `--needs-image`, `--needs-audio`, `--needs-video`
- `--json` (this command already prints indented JSON; keep that, and accept the flag so scripts can ask for it explicitly)

Rules:

- Do not add a free-text `--task` flag in this slice.
- If any of `--depth`, `--width`, `--latency`, or a checklist flag is set, do not call `ask_task_profile`.
- Require `--depth` and `--latency` on that path. Require a width: either `--width`, or at least one checklist flag. If any checklist flag is set, ignore `--width`, sum the flags, and set `width_source="checklist"`. If only `--width` is set, store the five flags as false and set `width_source="integer"` so a gestalt rerun is distinguishable from a checklist.
- If none of those flags are set, keep today’s interactive questionnaire.
- Empty catalog handling stays as it is.

Put `SCORER_VERSION = "metadata-prior-1"` in `catalog/score.py` and add it to the JSON dict in `cmd_recommend` after `match_models` returns. Do not change any threshold in that file in this slice. The constant is only a pin.

`--profile` is the follow-up inside this same todo, after the flags round-trip. Read a JSON file with the stdlib (`json` is already imported; `requirements.txt` has no YAML parser). The file holds the same fields as `TaskProfile`. Implement flags first.

**3. Check, then stop**

```powershell
python main.py recommend --depth 4 --width 2 --latency high --json
```

Run it twice against a non-empty `data/models.db`. The two JSON documents match, including `task.depth_tier`, `task.width_source`, and `scorer_version`. Then run once with `--multi-domain --constraint-density` and no `--width`, and confirm `width` is 2 and `width_source` is `checklist`.

Out of this slice: Pareto sets, leaderboard joins, `list` / `show`, refresh filters, and edits to the depth/width ladder.

### What to implement after this slice

**Score rationales** (`catalog/score.py`). Each of `score_depth_capacity`, `score_width_capacity`, `score_context`, and `score_agent` returns the integer it already returns, plus a list of short reasons (`reasoning_keyword`, `tools`, `context>=32000`, `params>=7B`). Store that list on the document under a `score_rationale` key and surface it on each recommendation. This is how you tell a real reasoning model from a card that mentions chain-of-thought in a related-work section. `_is_reasoning` in `catalog/fetch.py` is a substring search over the card, tags, and chat template. Yao et al. ([arXiv:2305.10601](https://arxiv.org/abs/2305.10601)) are why that boolean cannot mean “depth 5 tree search” by itself.

**Missing context, then catalog curation, then Pareto, then the skill vector.** Unknown `max_tokens` must stay missing rather than context score 1, or incomplete cards look weak for a reason you did not measure. Curate before joining benchmarks, or download-rank forks dominate the sample. Pareto ranking (quality proxy vs active parameters) is the decision rule in FrugalGPT (Chen, Zaharia, and Zou, [arXiv:2305.05176](https://arxiv.org/abs/2305.05176)): high latency stays one pre-inference pick; a cascade is only for batch, low-latency tasks. The skill vector is the FLASK-style weighted sum, filled from public scores, with the hand ladder kept beside it as `depth_capacity_prior`. Chinchilla ([arXiv:2203.15556](https://arxiv.org/abs/2203.15556)) and Distilling Step-by-Step (Hsieh et al., [arXiv:2305.02301](https://arxiv.org/abs/2305.02301)) are why cost uses active parameters, not a 7B cutoff. Do not start there. Those slices need the pinned profile from this one.

## CLI to add (not built)

Experiments need a fixed profile. The questionnaire can stay for demos.

```powershell
python main.py recommend --depth 4 --width 2 --latency high --json
python main.py recommend --profile tasks/live_defense.json --json
python main.py list
python main.py show Qwen/Qwen2.5-7B-Instruct
```

Flags and the checklist are specified in **Start here**. `--profile` is a JSON file with the same fields as `TaskProfile` (stdlib `json`; no YAML dependency). Every JSON result includes the task profile and a scorer version string. Width in the profile file is either the five booleans or an integer that was summed from them. Depth stores the tier name (`direct_mapping`, `single_step`, `linear_chain`, `iterative_loop`, `deep_tree`).

`refresh` gains filters: instruct checkpoints, one row per family, license, max active parameters. Default sample is a curated set, not raw download rank.

`list` and `show` read SQLite only.

Human output can be a short table. `--json` is the notebook format.

## Ranking to add (not built)

Keep smallest-that-fits for the high-latency case. Also emit the Pareto set of models that are not worse on both:

- quality proxy (skill-vector fitness once it exists; until then, say the proxy is still the prior)
- cost proxy (active parameters for MoE, total parameters for dense)

Print the three smallest models that clear the bar, and the Pareto set. Low latency (batch) is the setting where a cascade would later make sense (FrugalGPT, Chen, Zaharia, and Zou, [arXiv:2305.05176](https://arxiv.org/abs/2305.05176)). High latency stays a single pre-inference pick, which is the constraint RouteLLM optimizes ([arXiv:2406.18665](https://arxiv.org/abs/2406.18665)): one model per query, chosen before generation.

## Skill vector to add (not built)

Hand rules remain `depth_capacity_prior` / `width_capacity_prior`. Report them beside the new fitness so the study can see disagreements.

Normalize each skill to 0–1 inside the catalog. The task is weights over the same skills (the checkbox survey is those weights). Fitness is the weighted sum. Rank by fitness descending, then active parameters ascending.

| Skill | Source | Task side |
| --- | --- | --- |
| Knowledge | MMLU-Pro or GPQA on the Open LLM Leaderboard | multi-domain |
| Reasoning | GPQA, MATH, or BBH | depth 3–5 |
| Instruction following | IFEval | constraint density |
| Code / tools | LiveCodeBench, SWE-bench, existing tool flag | iterative depth, agent hint |
| Long context | RULER or a long-context suite; else the existing context buckets | noisy context |
| Cost | active parameter count; later tokens/sec | latency |

If a benchmark cell is null, the result says that skill is prior-only. Do not impute a fake leaderboard number.

Map leaderboard fields into the existing `mmlu`, `gpqa`, and `swe_bench` columns before adding new columns.

## Task measurement

Rewrite the interactive width question as five yes/no items from `notes/complexity_estimation_framework.md`, summed and clamped to 1–5. Print the depth tier definition and store the tier name.

Classical names, if the write-up needs them: Wood (1986, [doi:10.1016/0749-5978(86)90044-0](https://doi.org/10.1016/0749-5978(86)90044-0)) component / coordinative / dynamic complexity, and Campbell (1988, [doi:10.5465/amr.1988.4306985](https://doi.org/10.5465/amr.1988.4306985)). Depth is coordinative. Width mixes component complexity with noise and ambiguity. Latency is closer to dynamic complexity. The checklist implementation is in **Start here**.

Free-text task profiling stays out of scope until the checkbox instrument and the skill vector exist. Keyword NLP on a sentence is a weaker label than the checklist.

## Study this CLI should be able to run

Freeze about twenty open instruct models across families, roughly 1B–70B, with at least two reasoning models and two MoE models. Freeze about twelve sports tasks covering the four quadrants in the notes, plus one live/high-latency task. Two people apply the checkbox rubric. Join leaderboard skills. For each task, emit the prior ranking and the skill-vector ranking.

The result worth keeping is where they disagree: metadata depth says use the reasoner, and GPQA-plus-cost says use a smaller instruct model. Record which recommendation a human prefers. RouterBench (Hu et al., [arXiv:2403.12031](https://arxiv.org/abs/2403.12031)) is the evaluation shape to copy later if models are actually called: same prompts, many models, cost and quality together. Calling models is not part of this plan.

## Papers

Routing and cost:

- Hu et al., [RouterBench](https://arxiv.org/abs/2403.12031)
- Ong et al., [RouteLLM](https://arxiv.org/abs/2406.18665)
- Chen, Zaharia, and Zou, [FrugalGPT](https://arxiv.org/abs/2305.05176)
- Aggarwal et al., [AutoMix](https://arxiv.org/abs/2310.12963)
- Ding et al., [Hybrid LLM](https://arxiv.org/abs/2404.14618)
- Jiang et al., [LLM-Blender](https://arxiv.org/abs/2306.02561) (answer ranking after generation; skip while the tool is metadata-only)
- [AdaptiveLLM](https://arxiv.org/abs/2506.10525) (chain-of-thought length as difficulty, then a cheap classifier)
- [arXiv:2312.11511](https://arxiv.org/abs/2312.11511) (complexity class mapped onto model tiers; the authors say the mapping still needs work)

Model measurement:

- Liang et al., [HELM](https://arxiv.org/abs/2211.09110)
- Ye et al., [FLASK](https://arxiv.org/abs/2307.10928)
- Chiang et al., [Chatbot Arena](https://arxiv.org/abs/2403.04132)
- Hoffmann et al., [Chinchilla](https://arxiv.org/abs/2203.15556)
- Hsieh et al., [Distilling Step-by-Step](https://arxiv.org/abs/2305.02301)
- [Open LLM Leaderboard](https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard) and [Artificial Analysis](https://artificialanalysis.ai/) for skill and speed numbers

Task measurement:

- Wood, *Organizational Behavior and Human Decision Processes*, 1986, [doi:10.1016/0749-5978(86)90044-0](https://doi.org/10.1016/0749-5978(86)90044-0)
- Campbell, *Academy of Management Review*, 1988, [doi:10.5465/amr.1988.4306985](https://doi.org/10.5465/amr.1988.4306985)
- Yao et al., [Tree of Thoughts](https://arxiv.org/abs/2305.10601)
- Tang et al., [arXiv:2510.04311](https://arxiv.org/abs/2510.04311)
- Shojaee et al., [Illusion of Thinking](https://arxiv.org/abs/2506.06941)
- [“Which LLM should I use?”](https://arxiv.org/abs/2402.01687) is a student user study. Use it later as a human-agreement evaluation, not as a scoring function.

## Out of scope until the study runs

- Web UI or FastAPI
- Implementing RAG, fine-tuning, or a multi-agent harness (the hint only names them)
- SportQA as a full benchmark suite
- Training a learned router (RouteLLM-style) before the prior-vs-skill comparison exists
- Scoring every text-generation model on the Hub
