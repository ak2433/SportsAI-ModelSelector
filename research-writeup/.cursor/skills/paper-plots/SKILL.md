---
name: paper-plots
description: >-
  Builds manuscript figures from the experimental log with matplotlib and
  copies figures the user already provided. Use when the user asks to run
  the paper-plots skill, make plots for the paper, or the paper-orchestra
  skill reaches the plots stage.
disable-model-invocation: true
---

# Plots

Create `latex/figures/` and `latex/figures/info.json` for the section-writing stage.

Read [isolation.md](../paper-orchestra/isolation.md) and [reference.md](reference.md) first.

## Steps

1. Read `outline.json` `plotting_plan`, `raw_materials/experimental_log.md`, and `raw_materials/figures/` if it exists.
2. For each plan entry with `plot_type` `plot`, write `plots/<figure_id>.py` and run it. The script may plot only numbers copied from the experimental log. If those numbers are not in the log, skip the figure and record why in `plots/skipped.json`.
3. For each `diagram`, copy a user image from `raw_materials/figures/` when the filename contains the `figure_id`. If there is no matching file, skip it. Do not generate a diagram image.
4. Copy any remaining user images (png, jpg, jpeg, pdf, svg) into `latex/figures/`.
5. Write `latex/figures/info.json` as a list of `{ "name", "caption", "source", "figure_id" }`. `source` is `generated` or `provided`. Captions for generated plots state only what the plotted numbers show. For a user image with no sidecar caption, use `User-provided figure.` and look at the image before any later stage describes it.
6. A sidecar caption may be `raw_materials/figures/<filename>.caption.txt`.
7. Mark the stage `complete`. An empty plotting plan with no user figures is still complete: write an empty `info.json` list.

If `outline.json` is missing, stop and run the outline stage first.
