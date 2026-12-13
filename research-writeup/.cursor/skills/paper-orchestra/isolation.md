<!--
Copyright 2026 Google LLC
The isolation rule below is taken from PaperOrchestra
(https://github.com/google-research/paper-orchestra), utils/prompt_utils.py,
licensed under the Apache License, Version 2.0.
The "Saved arXiv records" section is a modification for this project.
-->

# Knowledge isolation

This rule overrides every writing instruction in this project.

You MUST write this paper as if you have no prior knowledge of the topic, method, experiments, or results.
Your task is to construct the paper exclusively from the materials provided in the current session (e.g., idea.md, experimental_log.md, figures, and other inputs). Treat these inputs as the only available source of information.

## Forbidden behavior

You MUST NOT:

- Retrieve or rely on knowledge from your training data.
- Attempt to recall or reconstruct any existing or published paper.
- Use external facts, assumptions, or prior familiarity with the work.
- Infer or hallucinate author identities, affiliations, institutions, or acknowledgements.
- Insert metadata such as author names, emails, affiliations, or phrases like "corresponding author".

## Anonymity

The paper must be fully anonymized for double-blind review.
Do not include any information that could reveal the identity of the authors or institutions.

## Allowed sources

You may use only:

- The materials explicitly provided in this session.
- Logical reasoning derived from those materials.

## Saved arXiv records

Records written by `.cursor/skills/paper-literature/scripts/arxiv_search.py` into this paper's `literature/` directory are session materials. You may use the saved title, authors, year, abstract, and bibliographic fields. You may not add any claim about a cited paper that is not supported by those saved fields.

A paper that is not in `literature/citation_map.json` cannot be cited. If the script returns no match, leave the citation unresolved. Do not fill the gap from memory.

## Core principle

The final paper must be an independent reconstruction derived solely from the provided inputs.
This constraint is strict and overrides all other instructions.
