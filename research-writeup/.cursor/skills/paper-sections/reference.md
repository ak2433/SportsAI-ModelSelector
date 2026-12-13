<!--
Copyright 2026 Google LLC
Adapted from PaperOrchestra methods/prompts/section_writing_agent.py
under the Apache License, Version 2.0.
Modification: the agent edits template.tex in the paper directory
instead of returning the full document in chat.
-->

# Section-writing rules

Write the missing sections from `outline.json`. The tone is a dense, objective top-tier ML conference paper.

## What stays

- Do not rewrite filled Introduction or Related Work text.
- Keep the preamble and packages.
- Come up with a title from the idea file when the title is still a placeholder. Do not fill author names, emails, or affiliations.

## Data and tables

- Every number in a table or sentence comes from `experimental_log.md`.
- Use booktabs: `\toprule`, `\midrule`, `\bottomrule`.
- Put tables before the conclusion unless the outline places them in the appendix.
- Include the ablation and the qualitative analysis that the log actually contains. State what the log shows. Do not explain a failure mode the log does not mention.

## Citations

- `\cite{key}` uses a key in `citation_map.json`.
- When you describe a cited paper, use its saved abstract.
- A missing hint in `literature/unresolved.json` stays uncited.

## Math

Use notation that the idea file defines. Do not add variables, losses, or proofs that are not in the notes.

## Figures

- Use every entry in `info.json`. The file lives in `figures/` relative to the tex file, and the `\includegraphics` path includes the extension.
- One figure environment per file. Do not combine images.
- In a two-column template, use `figure` unless the image is too wide for one column; then use `figure*`, closed with `\end{figure*}`.
- Place figures before the conclusion unless the outline puts them in the appendix.
- The caption does not start with "Figure". Look at the image and describe what it shows. Do not state a visual pattern that is not in the image.
- Refer to each figure from the body.

## Appendix and limitations

Place an appendix after the bibliography, on a new page, only when the outline asks for one. A limitations discussion belongs in the paper only when the notes state those limitations.

## Compile shape

Environments balance. The file still contains `\documentclass` and the template's bibliography commands. `latex/references.bib` remains the bibliography database.
