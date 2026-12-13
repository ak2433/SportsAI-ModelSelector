<!--
Copyright 2026 Google LLC
Adapted from PaperOrchestra methods/agents/literature_review_agent.py
and methods/prompts/literature_review_agent.py
under the Apache License, Version 2.0.
Modification: discovery goes through the arXiv API script instead of
Google Search plus Semantic Scholar. The writer edits template.tex
instead of returning a full LaTeX document in the chat.
-->

# Literature rules

## Which searches to run

From `intro_related_work_plan`:

- One `search` per introduction `search_directions` entry, then `accept` for the ids whose returned abstracts match that direction. `--section Introduction`. `--max-results 8`.
- One `search` per related-work `limitation_search_queries` entry, then `accept`. `--section` is `Related Work: <subsection_title>`. `--max-results 8`.

From `section_plan`, one task per `citation_hints` entry:

- `--section` is `<section_title> - <subsection_title>`.
- If the hint contains an exact title already written in the notes, use `title --title "..."`.
- Otherwise use `search --query` built from the artifact name in the hint, `--max-results 5`. `accept` the one returned id whose saved title or abstract identifies that artifact. If none does, record the hint in `unresolved.json` and do not choose a substitute.

Skip a task whose query would require a paper published on or after the cutoff.

## Introduction and related work

Write as a senior researcher. The introduction plan and the related-work plan are the structure. The idea file and the experimental log decide what this paper claims.

- Cite only keys present in `citation_map.json`. Every `\cite{key}` must match a key exactly.
- Introduction cites the broad context the saved papers support. Related work groups the saved papers into the planned clusters.
- A paper published on or after the cutoff must not appear. The script already drops those records; do not add them back.
- Do not write that this method beats a cited paper unless that paper is named in the experimental log as a comparison. Describe other saved papers as related work, using only their abstracts.
- Do not change `\usepackage[capitalize]{cleveref}` into `cleverref`.
- Keep the rest of `template.tex` unchanged, including packages and empty later sections.
- Leave the paper anonymous.
