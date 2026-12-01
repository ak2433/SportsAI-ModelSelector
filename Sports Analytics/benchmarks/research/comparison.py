"""Compare two matched model runs on the fixed evidence-assisted benchmark."""

from collections import defaultdict
import csv
from math import sqrt
from random import Random

from benchmarks.common import read_json, write_json

from .benchmark import CATEGORIES, digest
from .report import STATS_BOMB_LOGO
from .scoring import evaluate

CONFIDENCE_Z = 1.959963984540054
PROTOCOL_FIELDS = ("benchmark_version", "benchmark_sha256", "prompt_version", "settings",
                   "timeout_seconds", "provider", "runtime_version")
DIFFICULTIES = ("easy", "medium", "hard")
TASK_LABELS = {"retrieval": "Direct lookup", "calculation": "Two-cell addition",
               "filtering": "Two-team comparison", "multi_step": "Multi-step arithmetic"}


def wilson(correct, n):
    if n == 0:
        return None
    p = correct / n
    z = CONFIDENCE_Z
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / scale
    return [max(0, center - half) if correct else 0, min(1, center + half) if correct < n else 1]


def paired(results, seed=4900, replicates=10000):
    """Percentile bootstrap of the right-minus-left accuracy gap, stratified by sport."""
    splits = defaultdict(list)
    matrix = {"both_correct": 0, "left_only": 0, "right_only": 0, "neither": 0}
    for sport, left, right in results:
        matrix["both_correct" if left and right else
               "left_only" if left else "right_only" if right else "neither"] += 1
        splits[sport].append(int(right) - int(left))
    n = len(results)
    if not n:
        return {"n": 0, **matrix, "gap": None, "bootstrap_95": None}
    rng = Random(seed)
    draws = sorted(
        sum(sum(rng.choices(values, k=len(values))) for _, values in sorted(splits.items())) / n
        for _ in range(replicates)
    )
    lower = int(0.025 * (len(draws) - 1))
    upper = int(0.975 * (len(draws) - 1))
    return {"n": n, **matrix, "gap": (matrix["right_only"] - matrix["left_only"]) / n,
            "bootstrap_95": [draws[lower], draws[upper]]}


def bucket_questions(questions):
    groups = [("overall", "all", list(questions))]
    for axis, names in (("sport", sorted({q["sport"] for q in questions})),
                        ("category", CATEGORIES), ("difficulty", DIFFICULTIES)):
        groups.extend((axis, key, [q for q in questions if q[axis] == key])
                      for key in names if any(q[axis] == key for q in questions))
    groups.append(("family", "numerical_reasoning",
                   [q for q in questions if q["category"] in {"calculation", "multi_step"}]))
    return groups


def compare(public, private, bundles):
    if len(bundles) != 2:
        raise ValueError("Supply exactly two prediction bundles")
    metadata = [bundle["metadata"] for bundle in bundles]
    names = [row["model"] for row in metadata]
    fingerprint = digest(public)
    if (len(set(names)) != 2 or len({row.get("model_digest") for row in metadata}) != 2
            or any(row.get("run_kind") != "real_model"
            or row.get("benchmark_sha256") != fingerprint
            or row.get("benchmark_version") != public["version"]
            or not row.get("model_digest") for row in metadata)
            or any(key not in row for row in metadata for key in PROTOCOL_FIELDS)
            or any(metadata[0][key] != metadata[1][key] for key in PROTOCOL_FIELDS)):
        raise ValueError("Comparison requires different real models and matching benchmark and protocol metadata")
    scored_models, individual = [], {}
    for bundle, name in zip(bundles, names):
        predictions = bundle["predictions"]
        if {row["id"] for row in predictions} != {q["id"] for q in public["questions"]}:
            raise ValueError(f"{name}: a matched comparison requires attempting every question")
        scored = {}
        for mode in ("strict", "normalized"):
            summary, details = evaluate(public, private, predictions, name, bundle["metadata"],
                                        normalized=mode == "normalized")
            scored[mode] = {"summary": summary, "rows": {item["id"]: item for item in details}}
        scored_models.append(scored)
        individual[name] = {mode: list(scored[mode]["rows"].values()) for mode in scored}

    all_groups = []
    for axis, group, group_questions in bucket_questions(public["questions"]):
        item = {"axis": axis, "group": group, "models": {}, "paired": {}}
        for mode in ("strict", "normalized"):
            inputs = [[(q["sport"], model[mode]["rows"][q["id"]]["status"]) for q in group_questions]
                      for model in scored_models]
            for name, records in zip(names, inputs):
                states = [status for _, status in records]
                n = len(states) - states.count("excluded")
                correct = states.count("correct")
                item["models"].setdefault(name, {})[mode] = {
                    "n": n, "correct": correct, "invalid": states.count("invalid"),
                    "missing": states.count("missing"), "accuracy": correct / n if n else None,
                    "wilson_95": wilson(correct, n),
                }
            item["paired"][mode] = paired([
                (sport, left == "correct", right == "correct")
                for (sport, left), (_, right) in zip(*inputs)
                if left != "excluded" and right != "excluded"
            ])
        all_groups.append(item)
    normalized_summaries = [model["normalized"]["summary"] for model in scored_models]
    telemetry = ("latency_ms", "input_tokens", "output_tokens", "tool_calls", "cost_usd")
    return {
        "version": "sportsai-comparison-v1.1", "benchmark_version": public["version"],
        "benchmark_sha256": fingerprint, "model_order": names, "runs": dict(zip(names, metadata)),
        "scoring_versions": {mode: scored_models[0][mode]["summary"]["version"]
                             for mode in ("strict", "normalized")},
        "intervals": {"individual": "Wilson 95%", "paired": "paired percentile bootstrap 95%, by sport",
                      "replicates": 10000, "seed": 4900, "gap": "second model minus first model"},
        "groups": all_groups,
        "telemetry": {s["model"]: {
            "overall": {key: s["overall"][key] for key in telemetry},
            "by_sport": {sport: {key: row[key] for key in telemetry}
                         for sport, row in s["groups"]["sport"].items()},
        } for s in normalized_summaries},
    }, individual


def render_comparison(summary, out):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    with (out / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["axis", "group", "model", "scoring", "correct", "n", "accuracy",
                         "wilson_low", "wilson_high", "invalid", "missing"])
        for item in summary["groups"]:
            for name in summary["model_order"]:
                for mode in ("strict", "normalized"):
                    row = item["models"][name][mode]
                    writer.writerow([item["axis"], item["group"], name, mode, row["correct"], row["n"],
                                     row["accuracy"], *(row["wilson_95"] or (None, None)),
                                     row["invalid"], row["missing"]])

    def figure(title):
        fig, (ax, footer) = plt.subplots(2, 1, height_ratios=(1, 0.13), figsize=(8.2, 4.6),
                                         layout="constrained")
        ax.set_title(title, loc="left", weight="bold")
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.xaxis.grid(alpha=0.15)
        ax.set_axisbelow(True)
        footer.set_axis_off()
        footer.text(0, 0.5, "Soccer source: StatsBomb Open Data", fontsize=8, va="center")
        logo = footer.inset_axes((0.78, 0, 0.22, 1))
        logo.imshow(plt.imread(STATS_BOMB_LOGO))
        logo.set_axis_off()
        return fig, ax

    names = summary["model_order"]
    colors = ("#176875", "#a94c14")
    for axis in ("sport", "category"):
        groups = [row for row in summary["groups"] if row["axis"] == axis
                  and row["paired"]["normalized"]["n"]]
        if not groups:
            continue
        fig, ax = figure(f"Normalized accuracy by {'task' if axis == 'category' else 'sport'}")
        for i, (name, color) in enumerate(zip(names, colors)):
            rows = [row["models"][name]["normalized"] for row in groups]
            y = [pos + (i - .5) * .25 for pos in range(len(rows))]
            points = [r["accuracy"] for r in rows]
            ax.errorbar(points, y, color=color, fmt="o", capsize=3, label=name, lw=1.6,
                        xerr=[[max(0, p - r["wilson_95"][0]) for p, r in zip(points, rows)],
                              [max(0, r["wilson_95"][1] - p) for p, r in zip(points, rows)]])
        labels = [TASK_LABELS[row["group"]] if axis == "category" else row["group"].replace("_", " ").title()
                  for row in groups]
        counts = [row["paired"]["normalized"]["n"] for row in groups]
        ax.set_yticks(range(len(groups)), [f"{label} (n={n})" for label, n in zip(labels, counts)])
        ax.set_ylim(len(groups) - .45, -.6)
        ax.set_xlim(-.025, 1.025)
        ax.set_xticks([0, .25, .50, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_xlabel("Correct per scoreable item · Wilson 95% intervals")
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.20), frameon=False, ncols=2)
        fig.savefig(out / f"model_accuracy_by_{axis}.png", dpi=250)
        plt.close(fig)

    fig, ax = figure("Client latency on matched benchmark requests")
    for i, (name, color) in enumerate(zip(names, colors)):
        latency = summary["telemetry"][name]["overall"]["latency_ms"]
        left, right = (latency[k] for k in ("p50", "p95"))
        if left is None:
            continue
        ax.plot([left, right], [i, i], color=color, linewidth=3, marker="o")
        for x, offset in ((left, -.17), (right, .20)):
            ax.text(x, i + offset, f"{x:.0f} ms", ha="center", va="center", fontsize=9)
    ax.set_yticks(range(len(names)), [
        f"{name} (n={summary['telemetry'][name]['overall']['latency_ms']['n']})" for name in names
    ])
    ax.set_ylim(len(names) - .5, -.5)
    ax.set_xlim(left=0)
    ax.set_xlabel("Client latency (ms) · p50 to p95")
    fig.savefig(out / "model_latency.png", dpi=250)
    plt.close(fig)


def compare_files(benchmark, paths, out):
    public = read_json(benchmark / "questions.json")
    private = read_json(benchmark / "references.json")
    summary, detail = compare(public, private, [read_json(path) for path in paths])
    write_json(out / "comparison.json", summary)
    write_json(out / "per_question.json", detail)
    render_comparison(summary, out)
    return summary
