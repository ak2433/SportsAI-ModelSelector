<!--
Adapted for this project from PaperOrchestra's plotting plan.
PaperOrchestra renders figures with an image model. This skill plots
only numbers present in the experimental log and copies images the
user supplied. Copyright 2026 Google LLC applies to the plotting-plan
fields defined in methods/prompts/outline_agent.py.
-->

# Plot rules

## Generated plots

- Use matplotlib. Save a PNG under `latex/figures/<figure_id>.png`.
- Set the figure size from `aspect_ratio`. Use 8 inches on the long side.
- Put the plotted numbers in the Python file as literals, and add a comment pointing at the table or line in `experimental_log.md` they came from.
- Axis labels, legend entries, and the title use names from the log. Do not add a metric, baseline, or error bar that the log does not contain.
- If a cell is blank or marked unknown, omit that point.
- Run the script from the paper directory. If it raises, fix the script. If the log simply lacks the series, skip the figure instead of approximating it.
- Write a caption that reports the comparison the chart shows and does not claim a result the numbers do not support.

## Provided figures

Copy the file bytes. Do not redraw them. Do not merge several images into one file.

## info.json

```json
[
  {
    "name": "fig_main_comparison.png",
    "caption": "Caption grounded in the experimental log.",
    "source": "generated",
    "figure_id": "fig_main_comparison"
  }
]
```

`name` includes the extension. Section writing will pass that filename to `\includegraphics`.
