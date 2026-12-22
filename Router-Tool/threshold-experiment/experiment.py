"""Offline threshold experiment. Reads the router; never writes its files."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUTER_ROOT = HERE.parent
ROUTER_DIR = ROUTER_ROOT / "router"
sys.path.insert(0, str(ROUTER_DIR))

import route  # noqa: E402
import routing_config as cfg  # noqa: E402

PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
PROMPTS_PATH = HERE / "prompts.jsonl"
OUTPUTS = HERE / "outputs"
CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def prompt_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_prompts() -> list[dict]:
    rows = read_jsonl(PROMPTS_PATH)
    if not rows:
        raise SystemExit(f"Missing {PROMPTS_PATH}. Run prepare first.")
    return rows


def ranked_pools(models_path: Path | None = None) -> dict[str, list[dict]]:
    scores, prices, hub_ids = route.load_scores(models_path or route.MODELS_PATH)
    normalized = route.normalize(scores)
    pools = {}
    for category in cfg.CATEGORIES:
        reasoning = route.load_reasoning_models(hub_ids) if category in cfg.REASONING_CATEGORIES else set()
        ranked, _ = route.rank(category, normalized, prices, reasoning)
        if not ranked:
            raise SystemExit(f"No ranked models for {category}")
        pools[category] = ranked
    return pools


def choose_at(ranked: list[dict], margin: float) -> dict:
    """Same Simple rule as route.choose, with the threshold passed in."""
    floor = margin * ranked[0]["score"]
    eligible = [
        entry for entry in ranked
        if entry["score"] >= floor or math.isclose(entry["score"], floor, rel_tol=0, abs_tol=1e-12)
    ]
    return min(eligible, key=lambda entry: (entry["price"], -entry["score"], entry["model"]))


def threshold_grid(pools: dict[str, list[dict]]) -> list[float]:
    points = {0.0, float(PROTOCOL["current_margin"]), 1.0}
    for ranked in pools.values():
        top = ranked[0]["score"]
        for entry in ranked:
            points.add(round(entry["score"] / top, 6))
    ordered = sorted(points)
    mids = [round((left + right) / 2, 6) for left, right in zip(ordered, ordered[1:])]
    return sorted(set(ordered + mids))


def policy_table(pools: dict[str, list[dict]], thresholds: list[float]) -> list[dict]:
    rows = []
    for margin in thresholds:
        picks = {category: choose_at(ranked, margin)["model"] for category, ranked in pools.items()}
        rows.append({"margin": margin, "picks": picks})
    return rows


def prepare_prompts(parquet_path: Path) -> list[dict]:
    import pandas as pd

    frame = pd.read_parquet(parquet_path, columns=["Prompt", "Category", "Type"]).dropna()
    frame = frame[frame["Prompt"].str.strip().ne("")].copy()
    frame["Category"] = frame["Category"].map(cfg.canonical_category)
    frame["Type"] = frame["Type"].str.strip().str.capitalize()
    simple = frame[frame["Type"] == "Simple"]
    by_category = defaultdict(list)
    for record in simple.itertuples(index=False):
        by_category[record.Category].append(record.Prompt.strip())

    rng = random.Random(PROTOCOL["seed"])
    rows = []
    for category in sorted(by_category):
        prompts = sorted(set(by_category[category]))
        rng.shuffle(prompts)
        holdout_n = max(1, round(len(prompts) * PROTOCOL["holdout_fraction"])) if len(prompts) > 1 else 0
        holdout = set(prompts[:holdout_n])
        for prompt in prompts:
            rows.append({
                "id": prompt_id(prompt),
                "category": category,
                "split": "holdout" if prompt in holdout else "tune",
                "prompt": prompt,
            })
    rows.sort(key=lambda row: (row["split"], row["category"], row["id"]))
    if len({row["id"] for row in rows}) != len(rows):
        raise SystemExit("Prompt ids collided")
    return rows


def load_api_key() -> str:
    sys.path.insert(0, str(ROUTER_ROOT / "benchmark-fetcher"))
    from fetch import load_api_key as read_key

    key = read_key()
    if not key:
        raise SystemExit("Missing OPENROUTER_API_KEY in benchmark-fetcher/.env or the environment.")
    return key


def collect(split: str, limit: int | None, max_tokens: int) -> None:
    key = load_api_key()
    prompts = [row for row in load_prompts() if split == "all" or row["split"] == split]
    if limit is not None:
        prompts = prompts[:limit]
    path = OUTPUTS / "answers.jsonl"
    done = {(row["id"], row["model"]) for row in read_jsonl(path) if row.get("answer") and not row.get("error")}
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for prompt in prompts:
            for model in PROTOCOL["models"]:
                if (prompt["id"], model) in done:
                    continue
                record = {"id": prompt["id"], "model": model, "split": prompt["split"], "category": prompt["category"]}
                request = urllib.request.Request(
                    CHAT_URL,
                    data=json.dumps({
                        "model": model,
                        "messages": [{"role": "user", "content": prompt["prompt"]}],
                        "max_tokens": max_tokens,
                        "temperature": 0,
                    }).encode(),
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        payload = json.load(response)
                    usage = payload.get("usage") or {}
                    record.update({
                        "answer": (payload.get("choices") or [{}])[0].get("message", {}).get("content") or "",
                        "input_tokens": usage.get("prompt_tokens"),
                        "output_tokens": usage.get("completion_tokens"),
                        "cost_usd": usage.get("cost"),
                        "cost_source": "openrouter" if usage.get("cost") is not None else None,
                        "error": None,
                    })
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError) as error:
                    record.update({"answer": None, "input_tokens": None, "output_tokens": None, "cost_usd": None,
                                   "error": f"{type(error).__name__}: {error}"})
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                print(f"{prompt['id']} {model} {'error' if record['error'] else 'saved'}", flush=True)


def answer_index(rows: list[dict]) -> dict[tuple[str, str], dict]:
    latest = {}
    for row in rows:
        latest[(row["id"], row["model"])] = row
    return latest


def write_grade_sheet(path: Path) -> None:
    prompts = {row["id"]: row for row in load_prompts()}
    answers = [row for row in answer_index(read_jsonl(OUTPUTS / "answers.jsonl")).values() if row.get("answer")]
    rng = random.Random(PROTOCOL["seed"])
    rng.shuffle(answers)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["answer_id", "prompt", "answer", "grade"])
        writer.writeheader()
        for index, row in enumerate(answers, start=1):
            writer.writerow({
                "answer_id": f"{row['id']}:{row['model']}",
                "prompt": prompts[row["id"]]["prompt"],
                "answer": row["answer"],
                "grade": "",
            })
    print(f"Wrote {len(answers)} blinded answers to {path}")


def import_grades(path: Path) -> None:
    grades = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            grade = (row.get("grade") or "").strip().casefold()
            if grade not in PROTOCOL["grade_values"]:
                raise SystemExit(f"{row.get('answer_id')}: grade must be pass or fail")
            prompt_id, model = row["answer_id"].split(":", 1)
            grades.append({"id": prompt_id, "model": model, "grade": grade})
    write_jsonl(OUTPUTS / "grades.jsonl", grades)
    print(f"Wrote {len(grades)} grades")


def paired_bootstrap(left: list[int], right: list[int], seed: int, replicates: int = 2000) -> list[float]:
    rng = random.Random(seed)
    n = len(left)
    draws = []
    for _ in range(replicates):
        sample = [rng.randrange(n) for _ in range(n)]
        draws.append(sum(right[i] - left[i] for i in sample) / n)
    draws.sort()
    return [draws[int(0.025 * (replicates - 1))], draws[int(0.975 * (replicates - 1))]]


def evaluate_policy(prompts: list[dict], answers: dict, grades: dict, chooser) -> dict:
    passed = []
    costs = []
    missing = []
    for prompt in prompts:
        model = chooser(prompt)
        answer = answers.get((prompt["id"], model))
        grade = grades.get((prompt["id"], model))
        if not answer or answer.get("error") or grade not in PROTOCOL["grade_values"] or answer.get("cost_usd") is None:
            missing.append(prompt["id"])
            continue
        passed.append(1 if grade == "pass" else 0)
        costs.append(float(answer["cost_usd"]))
    n = len(passed)
    return {
        "n": n,
        "missing": missing,
        "pass_rate": (sum(passed) / n) if n else None,
        "mean_cost_usd": (sum(costs) / n) if n else None,
        "passed": passed,
    }


def svg_plot(points: list[dict], path: Path) -> None:
    usable = [point for point in points if point["pass_rate"] is not None and point["mean_cost_usd"] is not None]
    if not usable:
        return
    width, height, pad = 720, 420, 56
    xs = [point["mean_cost_usd"] for point in usable]
    ys = [point["pass_rate"] for point in usable]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(0.0, min(ys)), max(1.0, max(ys))
    if math.isclose(xmin, xmax):
        xmax = xmin + 1e-9
    def sx(value):
        return pad + (value - xmin) / (xmax - xmin) * (width - 2 * pad)
    def sy(value):
        return height - pad - (value - ymin) / (ymax - ymin) * (height - 2 * pad)
    circles = []
    for point in usable:
        circles.append(
            f'<circle cx="{sx(point["mean_cost_usd"]):.1f}" cy="{sy(point["pass_rate"]):.1f}" r="4" fill="#1f4e79"/>'
            f'<text x="{sx(point["mean_cost_usd"]) + 6:.1f}" y="{sy(point["pass_rate"]) - 6:.1f}" font-size="11">{point["label"]}</text>'
        )
    path.write_text(
        f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img" aria-label="Pass rate against mean cost">
<rect width="100%" height="100%" fill="white"/>
<text x="{width/2}" y="24" text-anchor="middle" font-size="16">Tune split: pass rate against mean cost</text>
<line x1="{pad}" y1="{height-pad}" x2="{width-pad}" y2="{height-pad}" stroke="#333"/>
<line x1="{pad}" y1="{pad}" x2="{pad}" y2="{height-pad}" stroke="#333"/>
<text x="{width/2}" y="{height-16}" text-anchor="middle" font-size="12">Mean cost per prompt (USD)</text>
<text x="16" y="{height/2}" text-anchor="middle" font-size="12" transform="rotate(-90 16 {height/2})">Pass rate</text>
{''.join(circles)}
</svg>
''',
        encoding="utf-8",
    )


def analyze(models_path: Path | None = None) -> dict:
    if cfg.SIMPLE_MARGIN != PROTOCOL["current_margin"]:
        raise SystemExit("Live SIMPLE_MARGIN changed; this experiment expects the router to stay at 0.8.")
    prompts = load_prompts()
    pools = ranked_pools(models_path)
    thresholds = threshold_grid(pools)
    policies = policy_table(pools, thresholds)
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    preview = {
        "live_simple_margin": cfg.SIMPLE_MARGIN,
        "thresholds": thresholds,
        "policies": policies,
        "always_best": {category: ranked[0]["model"] for category, ranked in pools.items()},
        "always_cheapest": {
            category: min(ranked, key=lambda entry: (entry["price"], -entry["score"], entry["model"]))["model"]
            for category, ranked in pools.items()
        },
    }
    (OUTPUTS / "policy_preview.json").write_text(json.dumps(preview, indent=2) + "\n", encoding="utf-8")

    grades = {(row["id"], row["model"]): row["grade"] for row in read_jsonl(OUTPUTS / "grades.jsonl")}
    answers = answer_index(read_jsonl(OUTPUTS / "answers.jsonl"))
    if not grades:
        report = {"status": "policy_preview_only", "preview": preview,
                  "next_step": "Collect answers, grade them, then run analyze again."}
        (OUTPUTS / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report

    tune = [row for row in prompts if row["split"] == "tune"]
    holdout = [row for row in prompts if row["split"] == "holdout"]
    rng = random.Random(PROTOCOL["seed"])

    def best(prompt):
        return pools[prompt["category"]][0]["model"]

    def cheapest(prompt):
        ranked = pools[prompt["category"]]
        return min(ranked, key=lambda entry: (entry["price"], -entry["score"], entry["model"]))["model"]

    random_pick = {}
    for prompt in prompts:
        ranked = pools[prompt["category"]]
        random_pick[prompt["id"]] = ranked[rng.randrange(len(ranked))]["model"]

    def threshold_chooser(margin):
        return lambda prompt: choose_at(pools[prompt["category"]], margin)["model"]

    tune_best = evaluate_policy(tune, answers, grades, best)
    curve = []
    for margin in thresholds:
        result = evaluate_policy(tune, answers, grades, threshold_chooser(margin))
        curve.append({"label": f"{margin:.3f}", "margin": margin, **{k: result[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")}})

    eligible = [
        row for row in curve
        if row["pass_rate"] is not None and tune_best["pass_rate"] is not None
        and row["pass_rate"] + 1e-12 >= tune_best["pass_rate"] - PROTOCOL["max_pass_rate_drop"]
        and not row["missing"]
    ]
    chosen = None
    if eligible and not tune_best["missing"]:
        chosen = min(eligible, key=lambda row: (row["mean_cost_usd"], -row["margin"]))

    baselines = {
        "always-best": evaluate_policy(tune, answers, grades, best),
        "always-cheapest": evaluate_policy(tune, answers, grades, cheapest),
        "random": evaluate_policy(tune, answers, grades, lambda prompt: random_pick[prompt["id"]]),
    }
    holdout_result = None
    if chosen is not None:
        chosen_holdout = evaluate_policy(holdout, answers, grades, threshold_chooser(chosen["margin"]))
        best_holdout = evaluate_policy(holdout, answers, grades, best)
        holdout_result = {
            "margin": chosen["margin"],
            "chosen": {k: chosen_holdout[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")},
            "always_best": {k: best_holdout[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")},
            "baselines": {
                name: {k: evaluate_policy(holdout, answers, grades, chooser)[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")}
                for name, chooser in (
                    ("always-cheapest", cheapest),
                    ("random", lambda prompt: random_pick[prompt["id"]]),
                )
            },
        }
        if chosen_holdout["n"] and chosen_holdout["n"] == best_holdout["n"] and not chosen_holdout["missing"] and not best_holdout["missing"]:
            holdout_result["pass_rate_gap_95"] = paired_bootstrap(best_holdout["passed"], chosen_holdout["passed"], PROTOCOL["seed"])

    plot_points = [{"label": row["label"], "pass_rate": row["pass_rate"], "mean_cost_usd": row["mean_cost_usd"]} for row in curve]
    for name, result in baselines.items():
        plot_points.append({"label": name, "pass_rate": result["pass_rate"], "mean_cost_usd": result["mean_cost_usd"]})
    svg_plot(plot_points, OUTPUTS / "tune_curve.svg")

    report = {
        "status": "complete" if chosen else "no_threshold_met_rule",
        "selection_rule": PROTOCOL["selection_rule"],
        "tune_always_best": {k: tune_best[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")},
        "tune_baselines": {name: {k: result[k] for k in ("n", "pass_rate", "mean_cost_usd", "missing")} for name, result in baselines.items()},
        "tune_curve": curve,
        "chosen_on_tune": None if chosen is None else {k: chosen[k] for k in ("margin", "n", "pass_rate", "mean_cost_usd")},
        "holdout": holdout_result,
        "live_simple_margin_unchanged": cfg.SIMPLE_MARGIN,
    }
    (OUTPUTS / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--parquet", type=Path, default=ROUTER_DIR / "training-data" / "Prompt-Engineering.parquet")
    collect_cmd = commands.add_parser("collect")
    collect_cmd.add_argument("--split", choices=("tune", "holdout", "all"), default="tune")
    collect_cmd.add_argument("--limit", type=int)
    collect_cmd.add_argument("--max-tokens", type=int, default=700)
    sheet = commands.add_parser("grade-sheet")
    sheet.add_argument("--out", type=Path, default=OUTPUTS / "grade_sheet.csv")
    imported = commands.add_parser("import-grades")
    imported.add_argument("path", type=Path)
    analyze_cmd = commands.add_parser("analyze")
    analyze_cmd.add_argument("--models", type=Path)
    args = parser.parse_args()

    if args.command == "prepare":
        rows = prepare_prompts(args.parquet)
        write_jsonl(PROMPTS_PATH, rows)
        counts = defaultdict(int)
        for row in rows:
            counts[(row["split"], row["category"])] += 1
        print(f"Wrote {len(rows)} Simple prompts to {PROMPTS_PATH}")
        for key in sorted(counts):
            print(f"  {key[0]:8} {key[1]:20} {counts[key]}")
    elif args.command == "collect":
        collect(args.split, args.limit, args.max_tokens)
    elif args.command == "grade-sheet":
        write_grade_sheet(args.out)
    elif args.command == "import-grades":
        import_grades(args.path)
    else:
        report = analyze(args.models)
        print(json.dumps({k: report[k] for k in report if k != "preview" and k != "tune_curve"}, indent=2))


if __name__ == "__main__":
    main()
