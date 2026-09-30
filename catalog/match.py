"""Match a task profile to catalog models.

Expects a profile from ask_task_profile (depth, modalities, tools first).
Hard-filters on modalities and tool/function calling, ranks with depth
(prefer reasoning when depth is high), and sets the architecture hint from depth.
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
    parameters_total: str | None


def _params_billions(doc: dict) -> float | None:
    arch = doc.get("architecture") or {}
    total = parse_params_billions(arch.get("parameters_total"))
    if arch.get("architecture_type") == "moe":
        active = parse_params_billions(arch.get("parameters_active"))
        return active if active is not None else total
    return total


def _has_tools(doc: dict) -> bool:
    mod = doc.get("modalities") or {}
    agentic = doc.get("agentic") or {}
    return bool(
        mod.get("tools")
        or agentic.get("tool_use")
        or agentic.get("function_calling")
    )


def _meets_requirements(doc: dict, profile: TaskProfile) -> bool:
    mod = doc.get("modalities") or {}
    if profile.needs_image and not mod.get("image"):
        return False
    if profile.needs_audio and not mod.get("audio"):
        return False
    if profile.needs_video and not mod.get("video"):
        return False
    if profile.needs_tools and not _has_tools(doc):
        return False
    return True


def _why_string(doc: dict) -> str:
    parts: list[str] = []
    reasoning = doc.get("reasoning") or {}
    if reasoning.get("reasoning_mode"):
        parts.append("reasoning")
    if _has_tools(doc):
        parts.append("tools")
    mod = doc.get("modalities") or {}
    if mod.get("image"):
        parts.append("image")
    if mod.get("audio"):
        parts.append("audio")
    if mod.get("video"):
        parts.append("video")
    ctx = doc.get("context") or {}
    if ctx.get("max_tokens") and ctx["max_tokens"] >= 32_000:
        parts.append("long context")
    arch = doc.get("architecture") or {}
    if arch.get("parameters_total"):
        parts.append(f"size={arch['parameters_total']}")
    return "; ".join(parts) if parts else "catalog entry"


def _pick_from_doc(doc: dict, meets: bool) -> ModelPick:
    arch = doc.get("architecture") or {}
    return ModelPick(
        model=doc["model"],
        meets_requirements=meets,
        why=_why_string(doc),
        parameters_total=arch.get("parameters_total"),
    )


def _sort_key(doc: dict, profile: TaskProfile) -> tuple:
    """Prefer reasoning when depth is high; otherwise smaller models first."""
    params = _params_billions(doc)
    params_sort = params if params is not None else float("inf")
    reasoning = (doc.get("reasoning") or {}).get("reasoning_mode") is True
    if profile.depth >= 4:
        return (0 if reasoning else 1, params_sort)
    return (params_sort,)


def match_models(catalog: list[dict], profile: TaskProfile, top_n: int = 3) -> dict:
    hint = architecture_hint(profile.depth)

    passing = [doc for doc in catalog if _meets_requirements(doc, profile)]
    passing.sort(key=lambda d: _sort_key(d, profile))

    if passing:
        picks = [_pick_from_doc(doc, True) for doc in passing[:top_n]]
        return {
            "task": asdict(profile),
            "architecture_hint": hint,
            "recommendations": [p.__dict__ for p in picks],
        }

    candidates = sorted(catalog, key=lambda d: _sort_key(d, profile))
    picks = [_pick_from_doc(doc, False) for doc in candidates[:top_n]]
    return {
        "task": asdict(profile),
        "architecture_hint": hint,
        "recommendations": [p.__dict__ for p in picks],
        "note": "No model matches modalities/tools; showing closest options.",
    }
