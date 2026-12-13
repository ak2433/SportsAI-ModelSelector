---
name: paper-literature
description: >-
  Finds citable papers through the arXiv API, writes references.bib and
  citation_map.json, and drafts Introduction and Related Work. Use when
  the user asks to run the paper-literature skill, collect citations, or
  the paper-orchestra skill reaches the literature stage.
disable-model-invocation: true
---

# Literature

Build the citation set from arXiv, then fill only the Introduction and Related Work in `latex/template.tex`.

Read [isolation.md](../paper-orchestra/isolation.md) and [reference.md](reference.md) first. The only way to add a paper is `arxiv_search.py`. Run it one command at a time so it can keep arXiv's request interval.

```bash
python3 .cursor/skills/paper-literature/scripts/arxiv_search.py search \
  --query "QUERY FROM THE OUTLINE" \
  --cutoff "$(tr -d '[:space:]' < papers/<paper-id>/cutoff.txt)" \
  --section "Introduction" \
  --reason "search direction text" \
  --max-results 8 \
  --out papers/<paper-id>/literature/candidates/001.json
```

`search` only lists candidates. After you read that file, keep an id when its returned title or abstract matches the search task, then save just those ids:

```bash
python3 .cursor/skills/paper-literature/scripts/arxiv_search.py accept \
  --src papers/<paper-id>/literature/candidates/001.json \
  --ids ARXIV_ID_1,ARXIV_ID_2 \
  --section "Introduction" \
  --reason "search direction text" \
  --merge papers/<paper-id>/literature/citation_map.json \
  --bib papers/<paper-id>/literature/references.bib
```

Use `title --merge --bib` when a hint already contains an exact title in the notes. For `research paper or technical report introducing 'Name'`, search that name and accept one id only when the returned title or abstract states that it introduces that name.

## Steps

1. Read `outline.json`, the idea file, the experimental log, and `cutoff.txt`.
2. Collect tasks the way [reference.md](reference.md) describes. Do not invent extra queries.
3. For each task, run `search`, read the candidate file, then run `accept` for the ids you kept. Append each command, the added keys, and the rejected count to `literature/search_log.json`.
4. Copy `literature/references.bib` to `latex/references.bib`.
5. Write `literature/unresolved.json` for hints that produced no accepted paper.
6. Update `outline.json`: add `citation_candidates` (keys from the map whose `found_in_section` matches that section) and remove `citation_hints`.
7. Edit `latex/template.tex` so Introduction and Related Work are filled. Leave every other section, the preamble, and the bibliography commands as they are.
8. Cite only keys in `literature/citation_map.json`. Use a saved abstract when you describe a paper. Mark the stage `complete`.

If `outline.json` is missing, stop and run the outline stage first.
