---
name: paper-orchestra
description: >-
  Writes an anonymous LaTeX manuscript from idea.md and an experimental log
  by running outline, arXiv literature review, plots, section writing,
  peer-review revision, and format. Use when the user asks to write a paper,
  run PaperOrchestra, or turn research notes into a conference manuscript.
---

# PaperOrchestra

Run the writing pipeline for one paper directory. Adapted from Google's PaperOrchestra pipeline. Prompts keep the Apache 2.0 copyright; see `NOTICE`.

## Start

1. Read [isolation.md](isolation.md) and obey it for every writing stage.
2. Read [workspace.md](workspace.md). Resolve the paper directory:
   - Use the directory the user named, or
   - Use the only `papers/*/` directory that contains an idea file and `experimental_log.md`.
   - If several match, ask which one.
3. Stop if the idea file, experimental log, `latex/template.tex`, or `latex/guidelines.md` is missing.
4. Ensure `cutoff.txt` and `pipeline_status.json` exist. Create them if they do not.
5. Run the first stage that is not `complete`, then each following stage. Skip a stage already marked `complete` unless the user asks to redo it.

## Stages

Read the stage skill and its `reference.md`, then follow them. Mark the stage `blocked` and stop when a required input is missing or the stage reports failure.

| Order | Stage | Skill |
| --- | --- | --- |
| 1 | outline | `.cursor/skills/paper-outline/SKILL.md` |
| 2 | literature | `.cursor/skills/paper-literature/SKILL.md` |
| 3 | plots | `.cursor/skills/paper-plots/SKILL.md` |
| 4 | sections | `.cursor/skills/paper-sections/SKILL.md` |
| 5 | refine | `.cursor/skills/paper-refine/SKILL.md` |
| 6 | format | `.cursor/skills/paper-format/SKILL.md` |

After the format stage, the manuscript PDF is `papers/<paper-id>/final_paper.pdf`.

## How to run

- "Write this paper" runs every incomplete stage in order.
- "Run the paper-literature skill" runs that stage only. Read that skill; do not start the others.
- "Start over" deletes generated files (`outline.json`, `literature/`, `latex/figures` generated plots, `snapshots/`, `drafts/`, `peer_reviews/`, worklogs, and the filled body of `template.tex` only if the user also asks to reset the tex). Keep `raw_materials/` and the conference template.
