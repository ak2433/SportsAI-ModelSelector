# SportsAI acquisition continuation

Started from `db1213463a12c94520dc81fbf35bf0ae9f8c25aa` on
`oles-data-acquisition-2026`. Remote main and the evaluation branch match
their previously published heads. The fourteen original Desktop files
remain untracked under the legacy data root. Branch work happens here
in the separate acquisition clone.

- Squiggle 1909 recovered via one public seasonal request; 94 games and
  four finals verified. The original bytes are backed up under the
  workspace's `work/SportsAI-research-scratch/squiggle-recovery/`.
- OpenDota verified all 161 pages and 16,100 unique IDs. Restart now
  derives the checkpoint from validated pages, serializes writers, and
  persists 429 cooldown. Fourteen offline tests passed, including
  interruption, duplicates, malformed payload, and targeted acquisition.
- Next: inventory all selected assets with bounded schema sampling, publish
  the dataset-selection manifest, and complete compatibility verification.
- Keep the original 14 files and all raw archives local. No large crawl,
  dataset move or evaluation change is in scope.
