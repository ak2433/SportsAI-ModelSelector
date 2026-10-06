from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from benchmarks.common import read_json


def _quality(result: dict[str, Any]) -> float | None:
    for key in ("exact_match", "accuracy", "score", "ordered_list_exact_match"):
        value = result.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _label(result: dict[str, Any], path: Path) -> str:
    meta = result.get("run_metadata") if isinstance(result.get("run_metadata"), dict) else {}
    for key in ("name", "architecture", "model", "run_id"):
        if meta.get(key):
            return str(meta[key])
    return path.stem


def _dominates(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Higher quality and no-worse known resource metrics dominate."""
    qa, qb = a.get("quality"), b.get("quality")
    if qa is None or qb is None:
        return False
    no_worse = qa >= qb
    strictly = qa > qb
    compared_resource = False
    for key in ("total_cost_usd", "mean_latency_ms"):
        va, vb = a.get(key), b.get(key)
        if va is None or vb is None:
            continue
        compared_resource = True
        no_worse = no_worse and va <= vb
        strictly = strictly or va < vb
    # With no shared resource metric, this becomes a pure quality comparison.
    return bool(no_worse and strictly and (compared_resource or qa > qb))


def compare(paths: list[Path]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in paths:
        result = read_json(path)
        if not isinstance(result, dict):
            continue
        case_id = str(result.get("case_id") or "unknown")
        grouped[case_id].append(
            {
                "label": _label(result, path),
                "path": str(path),
                "case_id": case_id,
                "quality": _quality(result),
                "coverage": result.get("coverage"),
                "total_cost_usd": result.get("total_cost_usd"),
                "mean_latency_ms": result.get("mean_latency_ms"),
                "total_input_tokens": result.get("total_input_tokens"),
                "total_output_tokens": result.get("total_output_tokens"),
                "total_tool_calls": result.get("total_tool_calls"),
            }
        )

    output: dict[str, Any] = {"cases": {}}
    for case_id, rows in sorted(grouped.items()):
        for row in rows:
            row["pareto_efficient"] = not any(_dominates(other, row) for other in rows if other is not row)
        rows.sort(
            key=lambda r: (
                r["quality"] is None,
                -(r["quality"] or 0),
                r["total_cost_usd"] if r["total_cost_usd"] is not None else float("inf"),
                r["mean_latency_ms"] if r["mean_latency_ms"] is not None else float("inf"),
            )
        )
        output["cases"][case_id] = {
            "runs": rows,
            "pareto_frontier": [r["label"] for r in rows if r["pareto_efficient"]],
        }
    return output
