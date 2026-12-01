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
