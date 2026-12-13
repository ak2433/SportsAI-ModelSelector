---
name: paper-review
description: >-
  Writes a peer-review JSON file for the current manuscript PDF, scored with
  the PaperOrchestra review rubric. Use when the user asks to run the
  paper-review skill, review the draft, or the paper-refine skill needs a
  new score.
disable-model-invocation: true
---

# Review

Write one review of the current manuscript to `peer_reviews/review_vN.json`. This skill scores the paper. It does not edit the paper.

Read [reference.md](reference.md) and follow that rubric. Do not read the idea file, the experimental log, or the citation map while reviewing. A reviewer sees the manuscript.

## Steps

1. Compile if `drafts/content_vN.pdf` does not already exist for this round:

```bash
bash .cursor/skills/paper-format/scripts/compile_latex.sh \
  papers/<paper-id>/latex template.tex \
  papers/<paper-id>/drafts/content_vN.pdf
```

If compilation fails, stop and report the log path. Do not invent a score.

2. Read the PDF text. `pdftotext` is appropriate when it is installed. Read the PDF pages as images when you need layout, but score the scientific content from the text.

3. Produce the review in a fresh subagent when you can start one. Give that subagent only [reference.md](reference.md) and the manuscript text. Ask it to return the JSON object and nothing else. If you cannot start a subagent, write the review yourself without opening the notes or the citation map.

4. Check the JSON against the fields and ranges in [reference.md](reference.md). Save it unchanged to `peer_reviews/review_vN.json`. `N` is `0` for the first review of a draft and increases by one after each revision.

5. Do not mark the refine stage complete. Review is an input to that stage.
