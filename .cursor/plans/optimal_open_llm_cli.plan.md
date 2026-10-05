---
name: Optimal Open LLM CLI
overview: "Keep the catalog, heuristic depth/width prior, and refresh/recommend CLI. Center the project on a research CLI that recommends an open-weight LLM for a task under a cost budget. Do not implement the skill vector, Pareto ranking, or the new commands until this plan is picked up."
todos:
  - id: noninteractive-recommend
    content: "Add non-interactive recommend: --depth/--width/--latency/--needs-* flags, --profile YAML, --json, and a scorer version string in every result"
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

Depth 4–5 and high width are often inference procedures (tree search, retrieval, multi-agent), not a property of the weights. Tang et al. (arXiv:2510.04311) supports the architecture hint: single agents lose consistency as depth grows. That result does not raise `depth_capacity` on the checkpoint.

## What stays

Leave these in place until a todo below replaces a specific behavior.

| Path | Role |
| --- | --- |
| `catalog/fetch.py` | Hub metadata only: params, MoE active vs total, context from `config.json`, tool and reasoning keyword flags, modalities. No weights. |
| `catalog/store.py` | SQLite flatten/unflatten. Columns `mmlu`, `gpqa`, `swe_bench` stay null until the skill-vector todo. |
| `catalog/score.py` | Uncalibrated **metadata prior**. Highest-tier depth, additive width, context and agent buckets, derived profile. |
| `catalog/match.py` | Hard filter `depth_capacity >= task.depth` and `width_capacity >= task.width`, modality flags, then smallest-that-fits (high latency) or closest depth then size. Fallback closest three with `meets_requirements: false`. |
| `task/survey.py` | Interactive questionnaire and the four-quadrant architecture hint. |
| `main.py` | `refresh --limit N` and interactive `recommend`. `recommend --task` stays unimplemented. |
| `notes/complexity_estimation_framework.md` | Task rubric. It is the hypothesis for task-side measurement, not proof that model integers use the same units. |
| Docker | `Dockerfile`, `docker-compose.yml`. CLI only. |

Known defect to fix when `store` or `fetch` is next touched: `thinking_tokens` is stored from the reasoning boolean in `model_info_to_document`, not a token count.

## Why the current scorer is only a prior

Do not treat `score_document` as fitness.

- Depth and width reuse the same bits. Reasoning sets depth to 5 and also adds width. Tools can add two width points and also raise depth. A card with tools, 32k context, a reasoning keyword, and 7B parameters maxes both axes, so the 2×2 profile collapses.
- Thresholds (7B, 1B, 8k, 32k, 128k, 1M) are round numbers, not a calibration study. Chinchilla (Hoffmann et al., arXiv:2203.15556) and distillation results (Hsieh et al., arXiv:2305.02301) say parameter count is a weak capability proxy. Use **active** parameters for MoE on both axes. Depth currently uses total parameters; width uses active parameters.
- Task depth (“how many dependent steps?”) and model depth (“card keyword or 7B with tools”) are different units. `model.depth >= task.depth` is an assumption to test.
- `_is_reasoning` substring-matches the card, tags, and chat template. That detects marketing language. Depth 5 in the notes is branch-and-prune search (Yao et al., Tree of Thoughts, arXiv:2305.10601).
- A monotonic ladder is likely false. Shojaee et al. (Illusion of Thinking, arXiv:2506.06941) find reasoning models hold on medium complexity and collapse as compositional depth grows.
- Missing `config.json` context becomes context score 1, which punishes incomplete cards.
- `refresh` takes the most-downloaded `text-generation` models, so the sample is quant forks, merges, and base checkpoints.
- `context_score` and `agent_score` are computed and then ignored by the matcher.
- The survey asks for one gestalt width. The notes ask for five checkboxes. The study needs the checkboxes.

## CLI to add (not built)

Experiments need a fixed profile. The questionnaire can stay for demos.

```powershell
python main.py recommend --depth 4 --width 2 --latency high --json
python main.py recommend --profile tasks/live_defense.yaml --json
python main.py list
python main.py show Qwen/Qwen2.5-7B-Instruct
```

Every JSON result includes the task profile and a scorer version string. Width in the profile file is either the five booleans or an integer that was summed from them. Depth stores the tier name (`direct_mapping`, `single_step`, `linear_chain`, `iterative_loop`, `deep_tree`).

`refresh` gains filters: instruct checkpoints, one row per family, license, max active parameters. Default sample is a curated set, not raw download rank.

`list` and `show` read SQLite only.

Human output can be a short table. `--json` is the notebook format.

## Ranking to add (not built)

Keep smallest-that-fits for the high-latency case. Also emit the Pareto set of models that are not worse on both:

- quality proxy (skill-vector fitness once it exists; until then, say the proxy is still the prior)
- cost proxy (active parameters for MoE, total parameters for dense)

Print the three smallest models that clear the bar, and the Pareto set. Low latency (batch) is the setting where a cascade would later make sense (FrugalGPT). High latency stays a single pre-inference pick.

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

Classical names, if the write-up needs them: Wood (1986) component / coordinative / dynamic complexity, and Campbell (1988). Depth is coordinative. Width mixes component complexity with noise and ambiguity. Latency is closer to dynamic complexity.

`recommend --task` free-text profiling stays out of scope until the checkbox instrument and the skill vector exist. Keyword NLP on a sentence is a weaker label than the checklist.

## Study this CLI should be able to run

Freeze about twenty open instruct models across families, roughly 1B–70B, with at least two reasoning models and two MoE models. Freeze about twelve sports tasks covering the four quadrants in the notes, plus one live/high-latency task. Two people apply the checkbox rubric. Join leaderboard skills. For each task, emit the prior ranking and the skill-vector ranking.

The result worth keeping is where they disagree: metadata depth says use the reasoner, and GPQA-plus-cost says use a smaller instruct model. Record which recommendation a human prefers. RouterBench (Hu et al., arXiv:2403.12031) is the evaluation shape to copy later if models are actually called: same prompts, many models, cost and quality together. Calling models is not part of this plan.

## Papers

Routing and cost:

- Hu et al., RouterBench, arXiv:2403.12031
- Ong et al., RouteLLM, arXiv:2406.18665
- Chen, Zaharia, and Zou, FrugalGPT, arXiv:2305.05176
- Aggarwal et al., AutoMix, arXiv:2310.12963
- Ding et al., Hybrid LLM, arXiv:2404.14618
- Jiang et al., LLM-Blender, arXiv:2306.02561 (answer ranking after generation; skip while the tool is metadata-only)
- AdaptiveLLM, arXiv:2506.10525 (chain-of-thought length as difficulty, then a cheap classifier)
- arXiv:2312.11511 (complexity class mapped onto model tiers; the authors say the mapping still needs work)

Model measurement:

- Liang et al., HELM, arXiv:2211.09110
- Ye et al., FLASK, arXiv:2307.10928
- Chiang et al., Chatbot Arena, arXiv:2403.04132
- Hoffmann et al., Chinchilla, arXiv:2203.15556
- Hsieh et al., Distilling Step-by-Step, arXiv:2305.02301
- Open LLM Leaderboard and Artificial Analysis for skill and speed numbers

Task measurement:

- Wood, *Organizational Behavior and Human Decision Processes*, 1986
- Campbell, *Academy of Management Review*, 1988
- Yao et al., Tree of Thoughts, arXiv:2305.10601
- Tang et al., arXiv:2510.04311
- Shojaee et al., Illusion of Thinking, arXiv:2506.06941
- arXiv:2402.01687 is a student user study (which model for which task). Use it later as a human-agreement evaluation, not as a scoring function.

## Out of scope until the study runs

- Web UI or FastAPI
- Implementing RAG, fine-tuning, or a multi-agent harness (the hint only names them)
- SportQA as a full benchmark suite
- Training a learned router (RouteLLM-style) before the prior-vs-skill comparison exists
- Scoring every text-generation model on the Hub
