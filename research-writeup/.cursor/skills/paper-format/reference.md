<!--
Copyright 2026 Google LLC
Adapted from PaperOrchestra methods/prompts/format_agent.py
and the formatting pass in methods/agents/content_refinement_agent.py
under the Apache License, Version 2.0.
Modification: one compile-checked layout pass, applied by editing
template.tex. Scientific content stays fixed.
-->

# Format rules

You are the last pass before the PDF is saved. Inspect the compiled PDF against `guidelines.md`.

## Figures and tables

- Place each figure and table at or before its first reference in the body.
- Do not leave a figure or table after the conclusion unless it is in the appendix.
- Include every file in `latex/figures/info.json`. Do not merge figures.
- Prefer a single-column `figure`. Use `width=1.0\linewidth` or `width=\linewidth`. Do not set both width and height.
- If a table overflows, use `\small` or `\footnotesize`, shorter headers, or `tabularx`. If a value disagrees with the experimental log, replace it with the log value.
- A figure or table that fills the column and stays inside the margin is not an error.

## Page limit

Count pages of the main matter through the first page of the references, or use the counting rule written in `guidelines.md` when it states one.

When the PDF is over that limit:

- Remove empty adjectives and repeated restatements.
- Merge very short paragraphs.
- Tighten space around floats with small negative `\vspace` only when the text still does not collide.

Do not remove the abstract, the stated contributions, the main result, or the conclusion to save space. If `guidelines.md` states no page limit, do not invent one.

## Text

- Correct typos and inconsistent terminology.
- A `\cite` key that is not in `citation_map.json` is removed or replaced with a key already in the map when that saved paper is the one the sentence describes. Do not add a new paper.
- If a section heading sits at the bottom of a column with no following text, adjust the break.
- Remove a page that contains only a float and no text by moving the float earlier.
- Do not change `cleveref` to `cleverref`.
- Do not add packages unless the template cannot express the fix without one.

## Worklog

```json
{
  "critical_errors": [],
  "minor_issues": [],
  "actions_taken": [],
  "outcome": "ACCEPTED_COMPILE_SUCCESS"
}
```
