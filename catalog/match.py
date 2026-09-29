"""Match a task profile to catalog models using the metadata prior.

Hard-filters on depth and width capacity, then prefers a smaller model.
Pareto ranking and leaderboard fitness are not implemented; see
.cursor/plans/optimal_open_llm_cli.plan.md.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from catalog.score import parse_params_billions
from task.survey import TaskProfile, architecture_hint


@dataclass
class ModelPick:
    model: str
    meets_requirements: bool
    why: str
    depth_capacity: int | None
    width_capacity: int | None
    parameters_total: str | None


def _params_billions(doc: dict) -> float | None:
    arch = doc.get("architecture") or {}
    total = parse_params_billions(arch.get("parameters_total"))
    if arch.get("architecture_type") == "moe":
        active = parse_params_billions(arch.get("parameters_active"))
        return active if active is not None else total
    return total


def _derived(doc: dict) -> tuple[int | None, int | None]:
    derived = doc.get("derived_scores") or {}
    return derived.get("depth_capacity"), derived.get("width_capacity")


def _meets_modality(doc: dict, profile: TaskProfile) -> bool:
    mod = doc.get("modalities") or {}
    if profile.needs_image and not mod.get("image"):
        return False
    if profile.needs_audio and not mod.get("audio"):
        return False
    if profile.needs_video and not mod.get("video"):
        return False
    return True


def _meets_capacity(doc: dict, profile: TaskProfile) -> bool:
    depth, width = _derived(doc)
    if depth is None or width is None:
        return False
    return depth >= profile.depth and width >= profile.width


def _why_string(doc: dict, profile: TaskProfile, meets: bool) -> str:
    parts: list[str] = []
    derived = doc.get("derived_scores") or {}
    if derived.get("overall_profile"):
        parts.append(f"profile={derived['overall_profile']}")
    reasoning = doc.get("reasoning") or {}
    if reasoning.get("reasoning_mode"):
        parts.append("reasoning")
    mod = doc.get("modalities") or {}
    if mod.get("tools"):
        parts.append("tools")
    ctx = doc.get("context") or {}
    if ctx.get("max_tokens") and ctx["max_tokens"] >= 32_000:
        parts.append("long context")
    arch = doc.get("architecture") or {}
    if arch.get("parameters_total"):
        parts.append(f"size={arch['parameters_total']}")
    if not meets:
        depth, width = _derived(doc)
        parts.append(f"capacity depth={depth} width={width} vs need {profile.depth}/{profile.width}")
    return "; ".join(parts) if parts else "catalog entry"


def _pick_from_doc(doc: dict, profile: TaskProfile, meets: bool) -> ModelPick:
    depth, width = _derived(doc)
    arch = doc.get("architecture") or {}
    return ModelPick(
        model=doc["model"],
        meets_requirements=meets,
        why=_why_string(doc, profile, meets),
        depth_capacity=depth,
        width_capacity=width,
        parameters_total=arch.get("parameters_total"),
    )


def _sort_key_passing(doc: dict, profile: TaskProfile) -> tuple:
    depth, _ = _derived(doc)
    params = _params_billions(doc)
    params_sort = params if params is not None else float("inf")
    if profile.latency == "high":
        return (params_sort,)
    depth_gap = abs((depth or 0) - profile.depth)
    return (depth_gap, params_sort)


def _shortfall(doc: dict, profile: TaskProfile) -> tuple[int, float]:
    depth, width = _derived(doc)
    depth_gap = max(0, profile.depth - (depth or 0))
    width_gap = max(0, profile.width - (width or 0))
    params = _params_billions(doc)
    params_sort = params if params is not None else float("inf")
    return (depth_gap + width_gap, params_sort)


def match_models(catalog: list[dict], profile: TaskProfile, top_n: int = 3) -> dict:
    hint = architecture_hint(profile.depth, profile.width)

    passing = [
        doc
        for doc in catalog
        if _meets_capacity(doc, profile) and _meets_modality(doc, profile)
    ]
    passing.sort(key=lambda d: _sort_key_passing(d, profile))

    if passing:
        picks = [_pick_from_doc(doc, profile, True) for doc in passing[:top_n]]
        return {
            "task": asdict(profile),
            "architecture_hint": hint,
            "recommendations": [p.__dict__ for p in picks],
        }

    candidates = [doc for doc in catalog if _meets_modality(doc, profile)]
    if not candidates:
        candidates = catalog
    candidates.sort(key=lambda d: _shortfall(d, profile))
    picks = [_pick_from_doc(doc, profile, False) for doc in candidates[:top_n]]
    return {
        "task": asdict(profile),
        "architecture_hint": hint,
        "recommendations": [p.__dict__ for p in picks],
        "note": "No model fully meets depth/width; showing closest options.",
    }
