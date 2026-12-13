---
name: paper-refine
description: >-
  Revises the LaTeX manuscript from peer-review feedback for up to three
  rounds, keeping a round only when the review scores hold or improve. Use
  when the user asks to run the paper-refine skill, address reviewer
  comments, or the paper-orchestra skill reaches the refine stage.
disable-model-invocation: true
---

# Refine

Revise `latex/template.tex` from review feedback. Read [isolation.md](../paper-orchestra/isolation.md) and [reference.md](reference.md) before editing. Read `.cursor/skills/paper-review/SKILL.md` each time a new review is required.

## Loop

1. Copy the current tex to `snapshots/content_v0.tex`.
2. Compile `drafts/content_v0.pdf` with `.cursor/skills/paper-format/scripts/compile_latex.sh`. If this fails, mark the stage `blocked` and stop.
3. Run the paper-review skill and save `peer_reviews/review_v0.json`.
4. For rounds 1, 2, and 3:
   - Edit the tex using the latest review, the experimental log, the citation map, the guidelines, and `content_refinement_worklog.json` if it exists.
   - Save `snapshots/content_v<round>.tex` after the edit and compile `drafts/content_v<round>.pdf`.
   - If compilation fails, restore the previous snapshot and stop the loop.
   - Run the paper-review skill into `peer_reviews/review_v<round>.json`. The reviewer must not see the idea file or this editing conversation; follow the review skill.
   - Apply the accept/revert test in [reference.md](reference.md).
   - On revert, restore the previous tex and stop. On accept, keep the new tex and continue.
5. Write `content_refinement_worklog.json` with one entry per round: scores before, scores after, deltas, and `outcome`.
6. Mark the stage `complete` and leave `latex/template.tex` as the last accepted version.

Missing log numbers, missing citations, and requests for new experiments are not inserted into the paper. Say that in the worklog.
