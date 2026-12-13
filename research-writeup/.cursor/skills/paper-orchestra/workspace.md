# Paper directory

Each manuscript lives in its own directory:

```text
papers/<paper-id>/
  cutoff.txt                      # YYYY-MM, written on the first run
  pipeline_status.json
  outline.json
  raw_materials/idea.md           # or idea_dense.md / idea_sparse.md
  raw_materials/experimental_log.md
  raw_materials/figures/          # optional images you already have
  literature/citation_map.json
  literature/references.bib
  literature/unresolved.json
  literature/search_log.json
  latex/template.tex
  latex/guidelines.md
  latex/references.bib
  latex/figures/info.json
  plots/                          # matplotlib scripts
  plots/skipped.json
  snapshots/                      # tex copies taken before each revision
  drafts/                         # compiled PDFs for each revision
  peer_reviews/review_vN.json
  content_refinement_worklog.json
  format_worklog.json
  final_paper.pdf
```

## Required before writing

- An idea file: `idea.md`, otherwise `idea_dense.md`, otherwise `idea_sparse.md`
- `raw_materials/experimental_log.md`
- `latex/template.tex` from the target conference
- `latex/guidelines.md` for that conference

If any of these is missing, stop and name the missing file. Do not invent a template or guidelines.

## Cutoff

`cutoff.txt` is a single `YYYY-MM` or `YYYY-MM-DD` value. Literature search keeps a paper only when its arXiv announcement time is strictly before the first instant of that cutoff. `2024-11` means before 2024-11-01.

If `cutoff.txt` is missing, write today's calendar month as `YYYY-MM` and tell the user the value.

## Status

`pipeline_status.json` uses this shape:

```json
{
  "paper_dir": "papers/<paper-id>",
  "cutoff": "YYYY-MM",
  "stages": {
    "outline": "pending",
    "literature": "pending",
    "plots": "pending",
    "sections": "pending",
    "refine": "pending",
    "format": "pending"
  }
}
```

Each stage is `pending`, `complete`, or `blocked`. Update the file at the start and end of a stage. On a later run, skip stages already marked `complete` unless the user asks to redo them.
