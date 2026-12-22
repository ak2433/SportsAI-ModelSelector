"""Prompt labels, candidate models, and routing policy."""

from pathlib import Path

# OpenRouter chat IDs. Order does not affect ranking.
CANDIDATES = [
    "anthropic/claude-fable-5.2",
    "anthropic/claude-opus-5.5",
    "google/gemini-4-carbon",
    "openai/gpt-6.1-sol",
    "anthropic/claude-sonnet-5.5",
    "google/gemini-4-hydrogen",
    "moonshotai/kimi-k3.1-pro",
    "anthropic/claude-haiku-5.5",
    "z-ai/glm-5.3",
    "z-ai/glm-5.3-flash",
]

# coding_index is empty for every model as of December 2026, so coding uses coding_agent_index.
AA_INDEXES = ("intelligence_index", "coding_agent_index", "agentic_index")
INTELLIGENCE, CODING, AGENTIC = (f"aa.{index}" for index in AA_INDEXES)
FALLBACK_SIGNALS = {INTELLIGENCE: 1}

# Use category weights only if they can rank at least this fraction of the
# candidates that intelligence alone could rank. Otherwise a few models with
# complete scores would win just because the rest were dropped.
MIN_SIGNAL_COVERAGE = 0.8

# Relative weights, applied after scaling each index across the snapshot.
CATEGORY_SIGNALS = {
    "Coding": {CODING: 3, INTELLIGENCE: 1},
    "Data manipulation": {CODING: 1, INTELLIGENCE: 1},
    "Problem solving": {CODING: 1, INTELLIGENCE: 4},
    "Logical Reasoning": {CODING: 1, INTELLIGENCE: 5},
    "Other": FALLBACK_SIGNALS,
}
CATEGORIES = tuple(CATEGORY_SIGNALS)
COMPLEXITIES = ("Simple", "Complex")
LEGACY_CATEGORIES = (
    "Open ended QA", "Classification", "Writing", "Text Summarization",
    "Language Translation", "Roleplaying",
)
_CATEGORY_LABELS = {
    **{name.casefold(): name for name in CATEGORIES},
    **{name.casefold(): "Other" for name in LEGACY_CATEGORIES},
    "logic": "Logical Reasoning",
}
CHECKPOINT = Path(__file__).with_name("outputs") / "distilbert-multitask"

# Low category confidence uses the same policy as Other.
MIN_CONFIDENCE = 0.6
REASONING_CATEGORIES = frozenset({"Problem solving", "Logical Reasoning"})
REASONING_BONUS = 0.02

# Simple prompts go to the cheapest model scoring at least this fraction of the best candidate.
SIMPLE_MARGIN = 0.8

# Blended price weights per token, roughly a 3:1 input-to-output token mix.
PROMPT_PRICE_WEIGHT = 0.75
COMPLETION_PRICE_WEIGHT = 0.25


def canonical_category(label: str) -> str:
    label = label.strip()
    return _CATEGORY_LABELS.get(label.casefold(), label)
