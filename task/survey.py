"""Interactive task profiling.

Width is one 1–5 answer. The notes rubric sums five checkboxes; that
checklist is planned and not implemented. Free-text --task profiling is
out of scope until the checklist exists.
"""

from __future__ import annotations

from dataclasses import dataclass


PROFILE_HIGH = 4


@dataclass
class TaskProfile:
    depth: int
    width: int
    latency: str  # low | medium | high
    needs_image: bool = False
    needs_audio: bool = False
    needs_video: bool = False
    summary: str = ""


def architecture_hint(depth: int, width: int) -> str:
    deep = depth >= PROFILE_HIGH
    wide = width >= PROFILE_HIGH
    if deep and wide:
        return "multi_agent_system"
    if deep:
        return "deep_reasoning_model"
    if wide:
        return "frontier_plus_rag"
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


def _read_choice(prompt: str, count: int) -> int:
    return _read_int(prompt, 1, count)


def ask_task_profile() -> TaskProfile:
    print("\nSports AI task profiler\n")
    print("Describe the task in one line (optional, for your notes):")
    summary = input("> ").strip()

    print(
        "\n1. Reasoning depth — pick the highest tier that fits:\n"
        "   1  Direct (single lookup or rewrite)\n"
        "   2  One intermediate step (e.g. find name, then look up stat)\n"
        "   3  Short chain (3–5 dependent steps)\n"
        "   4  Iterate (draft, check, fix)\n"
        "   5  Deep strategy (planning, many branches)\n"
    )
    depth = _read_choice("Depth (1–5): ", 5)

    print(
        "\n2. Task breadth (width) — how many dimensions at once?\n"
        "   1  Narrow (one domain, simple output)\n"
        "   2  Some constraints or context\n"
        "   3  Moderate (multiple rules or data sources)\n"
        "   4  Wide (many constraints, stakeholders, or noisy context)\n"
        "   5  Very wide (all of the above)\n"
    )
    width = _read_choice("Width (1–5): ", 5)

    print(
        "\n3. Input types:\n"
        "   1  Text only\n"
        "   2  Text + stats / tables (box scores, CSV)\n"
        "   3  Images (photos, diagrams, frames)\n"
        "   4  Audio or video\n"
        "   5  Several modalities\n"
    )
    media = _read_choice("Input (1–5): ", 5)
    needs_image = media in (3, 5)
    needs_audio = media in (4, 5)
    needs_video = media in (4, 5)

    print(
        "\n4. Time sensitivity:\n"
        "   1  Batch / season report (low)\n"
        "   2  Minutes OK (medium)\n"
        "   3  Live / in-game / real-time (high)\n"
    )
    latency_choice = _read_choice("Latency (1–3): ", 3)
    latency = ("low", "medium", "high")[latency_choice - 1]

    return TaskProfile(
        depth=depth,
        width=width,
        latency=latency,
        needs_image=needs_image,
        needs_audio=needs_audio,
        needs_video=needs_video,
        summary=summary,
    )
