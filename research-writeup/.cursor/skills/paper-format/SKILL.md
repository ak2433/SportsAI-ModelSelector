---
name: paper-format
description: >-
  Compiles the manuscript and fixes LaTeX layout against the conference
  guidelines without changing scientific claims. Use when the user asks to
  run the paper-format skill, compile the paper, fix overflow or page
  limit, or the paper-orchestra skill reaches the format stage.
disable-model-invocation: true
---

# Format

Make `latex/template.tex` match `latex/guidelines.md` and compile `papers/<paper-id>/final_paper.pdf`.

Read [reference.md](reference.md) first. Layout may change. Claims, numbers, and citations may not, except to correct a number that disagrees with `experimental_log.md` or a citation key that is absent from `literature/citation_map.json`.

## Steps

1. Copy the tex to `snapshots/format_v0.tex`.
2. Compile with:

```bash
bash .cursor/skills/paper-format/scripts/compile_latex.sh \
  papers/<paper-id>/latex template.tex \
  papers/<paper-id>/drafts/format_v0.pdf
```

3. Read the PDF and `guidelines.md`. Record every figure, every table, and any overflow, overlap, or page-limit problem in `format_worklog.json`.
4. If the log shows no layout problem and the PDF is within the page limit stated in the guidelines, copy `drafts/format_v0.pdf` to `final_paper.pdf` and mark the stage `complete`.
5. Otherwise edit only layout, spacing, and the corrections in [reference.md](reference.md). Compile to `drafts/format_v1.pdf`.
6. If the new PDF is missing, restore `snapshots/format_v0.tex`, keep `format_v0.pdf` as `final_paper.pdf`, and record `REJECTED_COMPILE_FAILURE`.
7. If the new PDF exists, copy it to `final_paper.pdf`, leave the edited tex in place, and record `ACCEPTED_COMPILE_SUCCESS`.
8. Mark the stage `complete`.

If `pdflatex` is missing, mark the stage `blocked` and tell the user. Do not describe a PDF you could not compile.
