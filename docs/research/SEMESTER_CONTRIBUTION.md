# Semester-final contribution summary

SportsAI studies model choice for sports tasks under quality and resource
constraints. Earlier work established four normalized sports datasets,
statistics utilities, source acquisition tracking, historical cases, and
separate published-benchmark support for SPORTREASON and SPORTU.

The research release adds a data audit, a reproducible 120-question
benchmark, a model-independent scorer, local experiment capture, aggregate
figures and a documented interface for Tony's model selector. It validates
eight local tables and pins the exact source file digests. An independent
regeneration produced byte-identical benchmark and reference files.

The evidence-assisted Qwen2.5 3B experiment completed all 120 items at
59.2% strict accuracy, with 185 ms median client latency. It answered all
32 lookup questions correctly and 3 of 28 multi-step questions correctly.
Twelve answers failed strict formatting. The release supports comparing
future models on identical inputs, but this semester's experiment provides
one measured baseline. General sports QA, ranking, and routing remain
distinct research questions.

Tony can link aggregate scores and latency distributions to catalog
checkpoints using provider, model tag and digest. Future lab work can add
models, broader task families, more representative samples and a separate
retrieval evaluation with a pinned corpus.

## Implementation provenance

- The existing project and datasets provided the starting point.
- Codex assisted with repository inspection, audit SQL, Python code, tests,
  experiment execution, figure generation and report drafting. Git
  checkpoints record the generated implementation and verification steps.
- The student's handoff includes the method, exact run outputs, limitations
  and reproducibility instructions for review and discussion.

## Phase 2 contribution

I can present an independently verified benchmark and a comparison of two
real local model checkpoints on the same 120 items. The original Qwen strict
score of 71/120 was reproduced. A versioned normalization policy recovered
ten correct, punctuated choices for 81/120. Phi scored 85/120 on the normalized
scale. The overall paired interval spans zero. Phi answered six more
two-cell addition questions, Qwen responded faster locally, and both
checkpoints scored 3/28 in multi-step arithmetic despite perfect direct
lookups. The exploratory intermediate-values prompt also exposed a
format-compliance problem.

The contribution is the validation, evaluation, experimental comparison,
and reproducible handoff. Tony's responsibility is the model catalog and
routing logic. Future work can validate task-specific routing with more
models, workloads and prompts.

Codex assisted with the independent validation implementation, scoring
policy implementation, test and experiment execution, result aggregation,
figures and drafting. The recorded runs, benchmark hashes, source checks and
Git history are available for my review before presenting. [Phase 2 report](RESULTS_V1_1.md).
