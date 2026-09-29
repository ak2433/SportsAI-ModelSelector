"""Metadata prior for model depth and width.

Thresholds and keyword flags are an uncalibrated baseline, not a fitness
measure. The replacement (rationales, active-parameter cost, skill vector)
is specified in .cursor/plans/optimal_open_llm_cli.plan.md and is not built here.
"""

LINEAR_CHAIN_PARAM_BILLIONS = 7
INSTRUCT_PARAM_BILLIONS = 1
LINEAR_CHAIN_MAX_TOKENS = 8_000
MID_CONTEXT_MAX_TOKENS = 16_000
ITERATIVE_LOOP_MAX_TOKENS = 32_000
LONG_CONTEXT_MAX_TOKENS = 128_000
FRONTIER_CONTEXT_MAX_TOKENS = 1_000_000


def parse_params_billions(value: str | None) -> float | None:
    if not value:
        return None

    text = str(value).strip().upper()
    try:
        if text.endswith("B"):
            return float(text[:-1])
        if text.endswith("M"):
            return float(text[:-1]) / 1000
        return float(text) / 1_000_000_000
    except ValueError:
        return None


def score_depth_capacity(model_info: dict) -> int:
    tools = (model_info.get("modalities") or {}).get("tools") is True
    reasoning = (model_info.get("reasoning") or {}).get("reasoning_mode") is True
    max_tokens = (model_info.get("context") or {}).get("max_tokens")
    params_b = parse_params_billions(
        (model_info.get("architecture") or {}).get("parameters_total")
    )

    if reasoning:
        return 5
    if tools and max_tokens is not None and max_tokens >= ITERATIVE_LOOP_MAX_TOKENS:
        return 4
    if (
        tools
        or (max_tokens is not None and max_tokens >= LINEAR_CHAIN_MAX_TOKENS)
        or (params_b is not None and params_b >= LINEAR_CHAIN_PARAM_BILLIONS)
    ):
        return 3
    if tools or (params_b is not None and params_b >= INSTRUCT_PARAM_BILLIONS):
        return 2
    return 1


def _params_billions_for_width(model_info: dict) -> float | None:
    architecture = model_info.get("architecture") or {}
    total_b = parse_params_billions(architecture.get("parameters_total"))
    if architecture.get("architecture_type") != "moe":
        return total_b

    active_b = parse_params_billions(architecture.get("parameters_active"))
    return active_b if active_b is not None else total_b


def score_width_capacity(model_info: dict) -> int:
    tools = (model_info.get("modalities") or {}).get("tools") is True
    code = (model_info.get("modalities") or {}).get("code") is True
    reasoning = (model_info.get("reasoning") or {}).get("reasoning_mode") is True
    max_tokens = (model_info.get("context") or {}).get("max_tokens")
    params_b = _params_billions_for_width(model_info)

    width_score = 0
    if params_b is not None and params_b >= LINEAR_CHAIN_PARAM_BILLIONS:
        width_score += 1
    if tools or code:
        width_score += 1
    if max_tokens is not None and max_tokens >= ITERATIVE_LOOP_MAX_TOKENS:
        width_score += 1
    if tools:
        width_score += 1
    if reasoning:
        width_score += 1
    return max(1, min(5, width_score))


def score_context(model_info: dict) -> int:
    max_tokens = (model_info.get("context") or {}).get("max_tokens")
    if max_tokens is None:
        return 1
    if max_tokens >= FRONTIER_CONTEXT_MAX_TOKENS:
        return 5
    if max_tokens >= LONG_CONTEXT_MAX_TOKENS:
        return 4
    if max_tokens >= ITERATIVE_LOOP_MAX_TOKENS:
        return 3
    if max_tokens >= MID_CONTEXT_MAX_TOKENS:
        return 2
    return 1


def score_agent(model_info: dict) -> int:
    tools = (model_info.get("modalities") or {}).get("tools") is True
    reasoning = (model_info.get("reasoning") or {}).get("reasoning_mode") is True
    max_tokens = (model_info.get("context") or {}).get("max_tokens")
    agentic = model_info.get("agentic") or {}
    agent_tools = (
        agentic.get("tool_use") is True or agentic.get("function_calling") is True
    )

    agent_score = 0
    if tools:
        agent_score += 1
    if reasoning:
        agent_score += 1
    if max_tokens is not None and max_tokens >= ITERATIVE_LOOP_MAX_TOKENS:
        agent_score += 1
    if max_tokens is not None and max_tokens >= LONG_CONTEXT_MAX_TOKENS:
        agent_score += 1
    if agent_tools:
        agent_score += 1
    return max(1, min(5, agent_score))


PROFILE_HIGH = 4


def overall_profile(depth: int, width: int) -> str:
    deep = depth >= PROFILE_HIGH
    wide = width >= PROFILE_HIGH
    if deep and wide:
        return "deep_generalist"
    if deep:
        return "deep_reasoner"
    if wide:
        return "wide_generalist"
    return "fast_specialist"


def score_document(model_info: dict) -> dict:
    depth = score_depth_capacity(model_info)
    width = score_width_capacity(model_info)

    reasoning = model_info.get("reasoning") or {}
    reasoning["depth_score"] = depth
    model_info["reasoning"] = reasoning

    modalities = model_info.get("modalities") or {}
    modalities["modality_width_score"] = width
    model_info["modalities"] = modalities

    context = model_info.get("context") or {}
    context["context_score"] = score_context(model_info)
    model_info["context"] = context

    agentic = model_info.get("agentic") or {}
    agentic["agent_score"] = score_agent(model_info)
    model_info["agentic"] = agentic

    derived = model_info.get("derived_scores") or {}
    derived["depth_capacity"] = depth
    derived["width_capacity"] = width
    derived["overall_profile"] = overall_profile(depth, width)
    model_info["derived_scores"] = derived

    return model_info
