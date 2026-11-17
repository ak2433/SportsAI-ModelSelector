"""Which benchmark scores count for each prompt category, and which models to route between.

Signal names:
    aa.<index>             Artificial Analysis: intelligence_index, coding_index, agentic_index
    da.<arena>.<category>  Design Arena Elo, e.g. da.models.codecategories, da.agents.spreadsheet
    or.<benchmark_type>    OpenRouter evals: gpqa_diamond, tau_bench_verified_airline, search_*

Each signal is rescaled to 0-1 across every model that has it. Weights are
relative; a model missing a signal is scored on the ones it has.
"""

# OpenRouter chat ids, from strongest and most expensive down to cheapest.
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

GENERAL = {"aa.intelligence_index": 1.0}
REASONING = {"aa.intelligence_index": 0.7, "or.gpqa_diamond": 0.3}

# Writing, summarization, translation, and roleplay have no OpenRouter
# benchmark, so they rank on general intelligence until there is a better score.
CATEGORY_SIGNALS = {
    "Coding": {
        "aa.coding_index": 0.5,
        "da.models.codecategories": 0.3,
        "aa.intelligence_index": 0.2,
    },
    "Data manipulation": {
        "aa.coding_index": 0.4,
        "aa.agentic_index": 0.2,
        "da.agents.spreadsheet": 0.2,
        "aa.intelligence_index": 0.2,
    },
    "Problem solving": REASONING,
    "Logical Reasoning": REASONING,
    "Open ended QA": GENERAL,
    "Classification": GENERAL,
    "Writing": GENERAL,
    "Text Summarization": GENERAL,
    "Language Translation": GENERAL,
    "Roleplaying": GENERAL,
}

# Used when the classifier is unsure, the category is unknown, or a model has none of the category's signals.
FALLBACK_SIGNALS = GENERAL
MIN_CONFIDENCE = 0.6

# Simple prompts go to the cheapest model scoring at least this fraction of the best candidate.
SIMPLE_MARGIN = 0.8

# Used when no Type checkpoint is trained and --type is not given.
DEFAULT_TYPE = "Complex"

# Blended price weights per token, roughly a 3:1 input-to-output token mix.
PROMPT_PRICE_WEIGHT = 0.75
COMPLETION_PRICE_WEIGHT = 0.25
