"""Render saved evaluation aggregates as tables and figures."""

import csv
from pathlib import Path

STATS_BOMB_LOGO = Path(__file__).resolve().parents[3] / "docs/research/assets/statsbomb-logo.png"


def report(summary, out, figures=True):
    out.mkdir(parents=True, exist_ok=True)
    overall = summary["overall"]
    rows = [("overall", "all", overall)]
    rows.extend((axis, name, row) for axis, groups in summary["groups"].items()
                for name, row in groups.items())
    with (out / "metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, lineterminator="\n", fieldnames=[
            "axis", "group", "scoreable", "correct", "attempted", "valid", "missing", "invalid",
            "excluded", "accuracy", "missing_rate", "invalid_rate", "latency_n", "latency_p50_ms",
            "latency_p95_ms", "input_tokens_n", "input_tokens_sum", "output_tokens_n",
            "output_tokens_sum", "tool_calls_n", "tool_calls_sum", "cost_usd_n", "cost_usd_sum",
        ])
        writer.writeheader()
        for axis, group, row in rows:
            flattened = {key: row[key] for key in writer.fieldnames if key in row
                         and not isinstance(row[key], dict)}
            extras = {}
            for metric in ("input_tokens", "output_tokens", "tool_calls", "cost_usd"):
                extras.update({f"{metric}_{key}": row[metric][key] for key in ("n", "sum")})
            latency = row["latency_ms"]
            writer.writerow(dict(flattened, axis=axis, group=group, latency_n=latency["n"],
                                 latency_p50_ms=latency["p50"], latency_p95_ms=latency["p95"],
                                 **extras))
    kind = summary["metadata"].get("run_kind", "unverified_submission")
    lines = [f"# {summary['model']} · {summary['benchmark_version']}", "",
             f"Run type `{kind}`. Benchmark hash `{summary['benchmark_sha256']}`.", "",
             "| Group | Correct / scoreable | Attempted | Valid | Missing | Invalid | Excluded |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for axis, group, row in rows:
        lines.append(f"| {axis} / {group} | {row['correct']} / {row['scoreable']} | "
                     f"{row['attempted']} | {row['valid']} | {row['missing']} | "
                     f"{row['invalid']} | {row['excluded']} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if figures and kind == "real_model" and summary["benchmark_kind"] == "research":
        plot(summary, out)


def plot(summary, out):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    sport = summary["groups"]["sport"]
    panels = [
        ("accuracy_by_sport", sport, "Accuracy", "accuracy", None, "#16697a"),
        ("accuracy_by_task", summary["groups"]["category"], "Accuracy", "accuracy", None, "#26547c"),
        ("latency_by_sport", sport, "Client latency p50 (s)", "latency_ms", "p50", "#96540e"),
    ]
    logo = plt.imread(STATS_BOMB_LOGO) if "soccer" in sport else None
    for filename, groups, label, metric, nested, color in panels:
        values = [(name.replace("_", " ").title(), row[metric] if nested is None else row[metric][nested],
                   row["scoreable"] if nested is None else row[metric]["n"]) for name, row in groups.items()]
        values = [(name, value / 1000 if nested else value, n)
                  for name, value, n in values if value is not None]
        if not values:
            continue
        labels, measures, counts = zip(*values)
        if logo is None:
            figure, ax = plt.subplots(figsize=(7.1, 3.25), layout="constrained")
        else:
            figure, (ax, footer) = plt.subplots(
                2, 1, height_ratios=(1, 0.15), figsize=(7.1, 3.6), layout="constrained"
            )
            footer.set_axis_off()
            footer.text(0, 0.5, "Soccer source: StatsBomb Open Data", va="center", fontsize=8)
            logo_ax = footer.inset_axes((0.74, 0, 0.26, 1))
            logo_ax.imshow(logo)
            logo_ax.set_axis_off()
        bars = ax.barh(labels, measures, color=color, height=0.55)
        ax.invert_yaxis()
        ax.set_xlabel(label)
        ax.set_title(summary["model"], loc="left", weight="bold")
        ax.set_xlim(0, max(max(measures), 0.01) * 1.30 if nested else 1.30)
        if not nested:
            ax.set_xticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
        bar_labels = [f"{v:.2f} s (n={n})" if nested else f"{v:.0%} (n={n})"
                      for v, n in zip(measures, counts)]
        ax.bar_label(bars, bar_labels, padding=5)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", alpha=0.2)
        ax.set_axisbelow(True)
        figure.savefig(out / f"{filename}.png", dpi=250)
        plt.close(figure)
