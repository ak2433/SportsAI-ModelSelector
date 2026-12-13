<!--
Copyright 2026 Google LLC
Adapted from PaperOrchestra methods/prompts/content_refinement_agent.py
and methods/agents/content_refinement_agent.py
under the Apache License, Version 2.0.
Modification: edits are applied to template.tex and accepted or reverted
from saved snapshots. The writer still may use only the experimental log
and the citation map.
-->

# Revision rules

You are the author in the revision phase. The review JSON is feedback. The experimental log is the ground truth for numbers. The citation map is the only bibliography.

## What to change

- Rewrite passages the review calls unclear, underspecified, or weakly motivated, using explanations already present in the idea file or the log.
- When a question can be answered from the log or the idea file, put that answer in the relevant section. Do not write a separate response letter.
- Keep passages the review lists as strengths, unless the page limit forces a cut.
- Ignore requests for new experiments, ablations, baselines, or numbers that are not in the experimental log.
- Add a citation only when its key is already in `citation_map.json`.
- Stay anonymous. Do not add a limitation the notes do not state.

## Accept or revert

Compare the new review with the previous accepted review.

Sub-scores are `Originality`, `Quality`, `Clarity`, `Significance`, `Soundness`, `Presentation`, and `Contribution`. `Overall` and `Confidence` are not part of the gain/drop sum.

- `Overall` increased: outcome `ACCEPTED_SCORE_INCREASE`. Continue.
- `Overall` decreased: outcome `REJECTED_SCORE_DECREASE`. Restore the previous snapshot and stop.
- `Overall` unchanged and the sub-score drop is greater than the gain: outcome `REJECTED_DEGRADATION`. Restore and stop.
- `Overall` unchanged and the gain is greater than or equal to the drop: outcome `ACCEPTED_NEUTRAL_IMPROVEMENT`. Continue.

## LaTeX

Keep the document class and packages. Close `figure*` with `\end{figure*}`. Do not change `cleveref` to `cleverref`. The file on disk after an accepted round is the full manuscript, not a diff.
