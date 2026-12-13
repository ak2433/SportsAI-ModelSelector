---
name: paper-sections
description: >-
  Fills the remaining LaTeX sections, tables, and figure includes from the
  outline, experimental log, and citation map. Use when the user asks to
  run the paper-sections skill, draft the method and experiments, or the
  paper-orchestra skill reaches the sections stage.
disable-model-invocation: true
---

# Sections

Finish `latex/template.tex` after Introduction and Related Work exist. Copy the finished file to `papers/<paper-id>/raw_draft_paper.tex`.

Read [isolation.md](../paper-orchestra/isolation.md) and [reference.md](reference.md) first. Read every image listed in `latex/figures/info.json` before writing a caption or a sentence about that figure.

## Steps

1. Read `outline.json`, the idea file, the experimental log, `literature/citation_map.json`, `latex/guidelines.md`, `latex/figures/info.json`, and `latex/template.tex`.
2. Fill sections that are still empty. Keep the Introduction and Related Work text, except for small consistency edits such as a forward reference to a section number.
3. Build tables from numbers in the experimental log. Include every generated and provided figure, each in its own figure environment, using the filename in `info.json`.
4. Cite only keys in the citation map, and only where `citation_candidates` lists them or the same key is already used earlier in the paper.
5. Leave the paper anonymous. Do not change the document class or replace `cleveref` with `cleverref`.
6. Save the full template and the `raw_draft_paper.tex` copy. Mark the stage `complete`.

If the citation map or `info.json` is missing, stop and name the stage that should create it.
