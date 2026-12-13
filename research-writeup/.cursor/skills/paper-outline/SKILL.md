---
name: paper-outline
description: >-
  Builds outline.json for a PaperOrchestra manuscript: plotting plan,
  introduction and related-work search plan, and section plan. Use when
  the user asks to run the paper-outline skill, draft an outline from
  idea.md and the experimental log, or the paper-orchestra skill reaches
  the outline stage.
disable-model-invocation: true
---

# Outline

Write `papers/<paper-id>/outline.json` from the idea file, the experimental log, `latex/template.tex`, and `latex/guidelines.md`.

Read [isolation.md](../paper-orchestra/isolation.md) and [reference.md](reference.md) before writing. Obey the isolation rule.

## Steps

1. Read the four inputs and `cutoff.txt`.
2. Use the `\section` commands in `template.tex` as the skeleton.
3. Write one JSON object with the keys `plotting_plan`, `intro_related_work_plan`, and `section_plan`. The schema and the scientific rules are in [reference.md](reference.md).
4. Citation hints name artifacts that appear in the idea file or the experimental log. Use the form `research paper or technical report introducing '<name>'`. Do not add author names or paper titles from memory.
5. Set this stage to `complete` in `pipeline_status.json`.

Do not write prose of the paper in this stage. Do not search arXiv here.
