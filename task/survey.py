"""Interactive task profile: depth, modalities, and tools are the first filter."""

from __future__ import annotations

from dataclasses import dataclass


PROFILE_HIGH = 4

DEPTH_TIERS = (
    "direct_mapping",
    "single_step",
    "linear_chain",
    "iterative_loop",
    "deep_tree",
)


@dataclass
class TaskProfile:
    depth: int
    depth_tier: str
    needs_image: bool = False
    needs_audio: bool = False
    needs_video: bool = False
    needs_tools: bool = False


def architecture_hint(depth: int) -> str:
    if depth >= PROFILE_HIGH:
        return "deep_reasoning_model"
    return "standard_or_slm"


def _read_int(prompt: str, min_val: int, max_val: int) -> int:
    while True:
        raw = input(prompt).strip()
        if not raw.isdigit():
            print(f"  Enter a number from {min_val} to {max_val}.")
            continue
        value = int(raw)
        if min_val <= value <= max_val:
            return value
        print(f"  Enter a number from {min_val} to {max_val}.")


def _read_yes_no(prompt: str) -> bool:
    while True:
        raw = input(prompt).strip().lower()
        if raw in ("y", "yes", "1"):
            return True
        if raw in ("n", "no", "0"):
            return False
        print("  Enter y or n.")


def _read_depth() -> int:
    print(
        "\n1. Reasoning depth — how much step-by-step thinking does the task need?\n"
        "   1  Direct (single lookup or rewrite)\n"
        "   2  One intermediate step (e.g. find name, then look up stat)\n"
        "   3  Short chain (3–5 dependent steps)\n"
        "   4  Iterate (draft, check, fix)\n"
        "   5  Deep strategy (planning, many branches)\n"
    )
    return _read_int("Depth (1–5): ", 1, 5)


def _read_modalities() -> tuple[bool, bool, bool]:
    print(
        "\n2. Modalities — which inputs does the task need beyond text?\n"
        "   Enter numbers separated by commas, or 0 for text only:\n"
        "   0  Text only\n"
        "   1  Image (photos, diagrams, frames)\n"
        "   2  Audio\n"
        "   3  Video\n"
    )
    while True:
        raw = input("Modalities: ").strip()
        if not raw or raw == "0":
            return False, False, False
        parts = [p.strip() for p in raw.replace(" ", ",").split(",") if p.strip()]
        if not parts or not all(p.isdigit() for p in parts):
            print("  Enter 0, or comma-separated choices from 1–3.")
            continue
        choices = {int(p) for p in parts}
        if not choices.issubset({0, 1, 2, 3}):
            print("  Enter 0, or comma-separated choices from 1–3.")
            continue
        if 0 in choices and choices != {0}:
            print("  Use 0 alone for text only, or pick from 1–3.")
            continue
        return 1 in choices, 2 in choices, 3 in choices


def _read_tools() -> bool:
    print(
        "\n3. Tool / function calling — does the task need the model to call tools "
        "(APIs, search, calculators, DB queries, etc.)?\n"
    )
    return _read_yes_no("Needs tools (y/n): ")


def ask_task_profile() -> TaskProfile:
    """First step of recommend: depth, modalities, then tools."""
    print("\nFind a model — step 1: task needs")
    print("Answer depth, modalities, and tools; those filter the catalog.\n")

    depth = _read_depth()
    needs_image, needs_audio, needs_video = _read_modalities()
    needs_tools = _read_tools()

    mods = []
    if needs_image:
        mods.append("image")
    if needs_audio:
        mods.append("audio")
    if needs_video:
        mods.append("video")
    mod_label = ", ".join(mods) if mods else "text only"
    print(
        f"\nFilter: depth={depth} ({DEPTH_TIERS[depth - 1]}), "
        f"modalities={mod_label}, tools={'yes' if needs_tools else 'no'}"
    )

    return TaskProfile(
        depth=depth,
        depth_tier=DEPTH_TIERS[depth - 1],
        needs_image=needs_image,
        needs_audio=needs_audio,
        needs_video=needs_video,
        needs_tools=needs_tools,
    )
