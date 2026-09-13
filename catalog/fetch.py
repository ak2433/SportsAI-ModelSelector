"""Pull Hugging Face Hub metadata into catalog documents.

This module does not write to SQLite and does not invent scores. Unknown
fields stay null. Run:

    python -m catalog.fetch
"""

# Lets this file use modern type hints (list[dict], str | None) on older Python.
from __future__ import annotations

import json  # parse config.json and pretty-print the final documents
import re  # regex: pull "30B-A3B" out of a model id
from typing import Any  # "this value could be several types" for _as_dict

# HfApi: list models on the Hub. hf_hub_download: fetch one file like config.json.
from huggingface_hub import HfApi, hf_hub_download

# ModelInfo is the Python object list_models() yields (id, tags, config, ...).
from huggingface_hub.hf_api import ModelInfo

# When you pass expand=, the Hub returns only these fields plus `id`.
# That is cheaper than cloning each git repo.
_EXPAND = [
    "tags",  # keywords: instruct, vision, moe, tool-use, ...
    "safetensors",  # includes a `total` parameter count when weights are safetensors
    "cardData",  # YAML frontmatter from the model card (README)
    "config",  # short Hub config (often missing max_position_embeddings)
    "pipeline_tag",  # Hub task label, e.g. text-generation
    "transformersInfo",  # extra Transformers metadata (auto_model, model_type)
]

# If any of these appear in Hub tags, treat the model as a reasoner.
_REASONING_TAG_HINTS = (
    "reasoning",
    "thinking",
    "chain-of-thought",
    "cot",
    "reasoner",
)
# Same idea, but search the repo id (Qwen/QwQ-32B, DeepSeek-R1, ...).
# Dashes on r1/o1 avoid matching random words that happen to contain "r1".
_REASONING_NAME_HINTS = (
    "reasoning",
    "thinking",
    "reasoner",
    "qwq",
    "-r1",
    "_r1",
    "r1-",
    "o1-",
    "o1_",
)
# Tags / pipeline names that mean the model takes images.
_IMAGE_HINTS = (
    "image-text-to-text",
    "image-to-text",
    "visual-question-answering",
    "vision",
    "multimodal",
    "vlm",
)
# Same for audio, video, code, tool-calling, and Mixture-of-Experts.
_AUDIO_HINTS = ("audio-text-to-text", "automatic-speech-recognition", "audio", "speech")
_VIDEO_HINTS = ("video-text-to-text", "video")
_CODE_HINTS = ("code", "code-generation")
_TOOL_HINTS = ("tool-use", "tools", "function-calling", "function_calling", "tool_call")
_MOE_HINTS = ("moe", "mixtral")
# pipeline_tag values that mean "this model reads/writes text".
_TEXT_PIPELINES = {
    "text-generation",
    "text2text-generation",
    "conversational",
    "summarization",
    "translation",
}


def _as_dict(value: Any) -> dict:
    """Turn Hub objects into a plain dict we can .get() keys from.

    Hub fields are sometimes a dict, sometimes a dataclass, sometimes None.
    """
    if value is None:  # missing config → empty dict so later .get() does not crash
        return {}
    if isinstance(value, dict):  # already a dict; use it as-is
        return value
    if hasattr(value, "to_dict"):  # some Hub objects expose to_dict()
        return value.to_dict()
    # Last resort: a dataclass's public attributes live in __dict__.
    # `or {}` means "if __dict__ is missing/empty, still return a dict".
    return getattr(value, "__dict__", {}) or {}


def _tags(info: ModelInfo) -> set[str]:
    """Lowercased tag set for easy 'is vision in tags?' checks.

    A set ignores duplicates and makes `in` checks fast.
    """
    # info.tags can be None; `or []` becomes an empty list in that case.
    # str(t).lower() so "Vision" and "vision" count as the same tag.
    tags = [str(t).lower() for t in (info.tags or [])]
    if info.pipeline_tag:  # also treat the task name as a tag (e.g. text-generation)
        tags.append(info.pipeline_tag.lower())
    return set(tags)  # list → set, e.g. {"instruct", "text-generation"}


def _name_blob(info: ModelInfo) -> str:
    """Repo id in lowercase so name searches are case-insensitive."""
    return info.id.lower()  # "Qwen/Qwen3-8B" → "qwen/qwen3-8b"


def _has_any(haystack: str | set[str], needles: tuple[str, ...]) -> bool:
    """True if any needle appears in a string or in a set of tags.

    haystack: either the lowercased model id, or the tag set.
    needles: the hint tuple we are looking for.
    `any(...)` is True as soon as one comparison succeeds.
    """
    if isinstance(haystack, set):
        text = " ".join(haystack)  # join tags so "chain-of-thought" can match inside the blob
        # n in haystack: exact tag match. n in text: substring match across tags.
        return any(n in haystack or n in text for n in needles)
    # haystack is a string (the model id): substring search only.
    return any(n in haystack for n in needles)


def format_param_count(count: int | None) -> str | None:
    """Turn 27_000_000_000 into '27B'. Returns None if we have no count."""
    if count is None or count <= 0:  # unknown or junk → JSON null later
        return None
    if count >= 1_000_000_000:  # billions
        billions = count / 1_000_000_000  # 8_200_000_000 → 8.2
        # Whole numbers (7B, 27B) print without a decimal.
        # abs(x - round(x)) < 0.05 means "close enough to an integer".
        if billions >= 10 or abs(billions - round(billions)) < 0.05:
            return f"{round(billions)}B"  # 27.0 → "27B"
        return f"{billions:.1f}B"  # 8.19 → "8.2B"
    if count >= 1_000_000:  # millions (same rounding idea)
        millions = count / 1_000_000
        if millions >= 10 or abs(millions - round(millions)) < 0.05:
            return f"{round(millions)}M"
        return f"{millions:.1f}M"
    return str(count)  # tiny toy models: keep the raw integer as a string


def _param_total(info: ModelInfo) -> int | None:
    """Parameter count from Hub safetensors metadata (not from the file name)."""
    safetensors = info.safetensors  # SafeTensorsInfo object, a dict, or None
    if safetensors is None:  # GGUF repos often have no safetensors metadata
        return None
    # Object style: safetensors.total. getattr(..., None) if the attr is missing.
    total = getattr(safetensors, "total", None)
    if total is None and isinstance(safetensors, dict):  # dict style: safetensors["total"]
        total = safetensors.get("total")
    # int(total) if we got a number, else None. `if total` is False for 0/None.
    return int(total) if total else None


def _name_param_sizes(info: ModelInfo) -> tuple[str | None, str | None]:
    """Read sizes from names like Qwen3-Coder-30B-A3B (total 30B, active 3B).

    Returns (parameters_total, parameters_active). Active is only set for MoE names.
    """
    # (\d+(?:\.\d+)?)  = 30 or 3.5
    # B-A              = literal "B-A" in 30B-A3B
    # Second group     = active experts size
    match = re.search(
        r"(\d+(?:\.\d+)?)B-A(\d+(?:\.\d+)?)B",
        info.id,  # search the full "org/name" string
        flags=re.IGNORECASE,  # "30b-a3b" still matches
    )
    if match:  # found a MoE-style name
        return f"{match.group(1)}B", f"{match.group(2)}B"  # group(1)=total, group(2)=active
    # Fallback: any "8B" / "0.6B" in the id (no active size).
    match = re.search(r"(\d+(?:\.\d+)?)B", info.id, flags=re.IGNORECASE)
    if match:
        return f"{match.group(1)}B", None  # total from name, active unknown
    return None, None  # name had no "12B"-style token


def _download_transformers_config(model_id: str) -> dict:
    """Hub list `config` omits context length; config.json has max_position_embeddings.

    Gated or GGUF-only repos often have no config.json — return {} and leave
    those fields null instead of crashing.
    """
    try:
        # Downloads (or uses cache) of that repo's config.json. Returns a local path.
        path = hf_hub_download(repo_id=model_id, filename="config.json")
        # encoding="utf-8" so non-English cards do not blow up on Windows.
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)  # file text → Python dict
    except Exception:  # 404, gated, network error, bad JSON, ...
        return {}  # caller treats missing keys as null
    # config.json must be a JSON object `{}`, not a list.
    return data if isinstance(data, dict) else {}


def _model_config(info: ModelInfo) -> dict:
    """Merge Hub metadata with config.json when the listing is incomplete."""
    raw = _as_dict(info.config)  # Hub listing config → dict
    # Sometimes the real fields are nested under "model_config".
    if "model_config" in raw and isinstance(raw["model_config"], dict):
        raw = {**raw, **raw["model_config"]}  # copy nested keys up to the top level
    downloaded = _download_transformers_config(info.id)  # full transformers config.json
    merged = {**raw, **downloaded}  # downloaded keys overwrite Hub keys on conflict
    # Keep Hub tokenizer_config (chat template lives there) if config.json lacks it.
    if "tokenizer_config" in raw and "tokenizer_config" not in downloaded:
        merged["tokenizer_config"] = raw["tokenizer_config"]
    return merged


def _chat_template(config: dict) -> str:
    """Jinja template that formats chat messages; often contains <think> / tool_call."""
    tokenizer_config = config.get("tokenizer_config") or {}  # missing → {}
    if isinstance(tokenizer_config, dict):
        # .get returns None if the key is absent; `or ""` makes that an empty string.
        return str(tokenizer_config.get("chat_template") or "")
    return ""  # tokenizer_config was some other type


def _context_length(config: dict) -> int | None:
    """First matching context-window key in config.json. Different families use different names."""
    for key in (
        "max_position_embeddings",  # LLaMA, Qwen, most modern transformers
        "max_seq_len",
        "max_sequence_length",
        "seq_length",
        "n_positions",  # GPT-2
        "model_max_length",
    ):
        value = config.get(key)  # None if that key is not present
        if isinstance(value, int) and value > 0:  # ignore junk like 0 or a string
            return value  # take the first hit; do not keep searching
    return None  # none of the keys existed


def _architecture_type(info: ModelInfo, config: dict, tags: set[str]) -> str:
    """'moe' if Mixture-of-Experts, otherwise 'dense' (every parameter used every token)."""
    # Tags or the repo name mention moe / mixtral.
    if _has_any(tags, _MOE_HINTS) or _has_any(_name_blob(info), _MOE_HINTS):
        return "moe"
    # Qwen-style name: 30B-A3B means 30B total, 3B active experts.
    if re.search(r"\d+B-A\d+", info.id, flags=re.IGNORECASE):
        return "moe"
    # Transformers config fields that only MoE models set.
    for key in ("num_local_experts", "num_experts", "n_routed_experts", "moe_num_experts"):
        if config.get(key):  # non-zero / non-None counts as MoE
            return "moe"
    architectures = config.get("architectures") or []  # e.g. ["Qwen3MoeForCausalLM"]
    # any(...) is True if some architecture class name contains "moe".
    if any("moe" in str(a).lower() for a in architectures):
        return "moe"
    return "dense"  # default: standard dense transformer


def _family(info: ModelInfo, config: dict) -> str | None:
    """Human-ish family name: qwen3, gpt2, llama. Best-effort fallbacks."""
    model_type = config.get("model_type")  # official transformers type string
    if isinstance(model_type, str) and model_type.strip():  # non-empty string
        return model_type.replace("_", "-")  # "llama_3" → "llama-3"
    architectures = config.get("architectures") or []  # list of class names
    if architectures:
        # "Qwen3ForCausalLM" → "Qwen3"  (strip the task suffix)
        name = re.sub(r"For[A-Z].*$", "", str(architectures[0]))
        if name.lower() not in {"auto", "automodel"}:  # skip useless generic names
            return name
    transformers_info = getattr(info, "transformers_info", None)  # may not exist
    if transformers_info is not None:
        # Prefer model_type; fall back to auto_model (often "AutoModelForCausalLM").
        arch = getattr(transformers_info, "model_type", None) or getattr(
            transformers_info, "auto_model", None
        )
        if arch:
            name = re.sub(r"For[A-Z].*$", "", str(arch))
            if name.lower() not in {"auto", "automodel"}:
                return name
    if "/" in info.id:  # last resort: org from "Qwen/Qwen3-8B" → "Qwen"
        return info.id.split("/", 1)[0]  # split once; take the left part
    return None  # no org slash and no config — give up


def _is_reasoning(info: ModelInfo, tags: set[str], config: dict) -> bool:
    """True if the model is built to do extra thinking / chain-of-thought."""
    template = _chat_template(config).lower()  # lowercase so <Think> still matches
    # Qwen3-style templates wrap hidden reasoning in <think> or reasoning_content.
    if "<think>" in template or "reasoning_content" in template:
        return True
    # Otherwise: Hub tags or the repo id (QwQ, R1, ...).
    return _has_any(tags, _REASONING_TAG_HINTS) or _has_any(_name_blob(info), _REASONING_NAME_HINTS)


def _uses_tools(tags: set[str], config: dict) -> bool:
    """True if the model is set up for function / tool calling."""
    template = _chat_template(config).lower()
    if "tool_call" in template or "<tools>" in template:  # chat template knows tools
        return True
    return _has_any(tags, _TOOL_HINTS)  # or Hub tagged it as tool-use


def model_info_to_document(info: ModelInfo) -> dict:
    """Map one Hub ModelInfo object onto the catalog JSON schema.

    Scores and benchmarks stay null: those come from a later scorer, not Hub tags.
    """
    tags = _tags(info)  # lowercased tag set
    config = _model_config(info)  # Hub config + downloaded config.json
    reasoning = _is_reasoning(info, tags, config)  # bool: thinking model?
    tools = _uses_tools(tags, config)  # bool: function calling?
    pipeline = (info.pipeline_tag or "").lower()  # "" if Hub omitted the task
    name_total, name_active = _name_param_sizes(info)  # sizes parsed from the id
    # Prefer the exact safetensors count; if Hub has none, use the name ("30B").
    parameters_total = format_param_count(_param_total(info)) or name_total

    return {
        "model": info.id,  # Hub repo id, e.g. "Qwen/Qwen3-8B"
        "architecture": {
            "family": _family(info, config),
            "parameters_total": parameters_total,
            "parameters_active": name_active,  # only filled for 30B-A3B-style names
            "architecture_type": _architecture_type(info, config, tags),
        },
        "reasoning": {
            "reasoning_mode": reasoning,
            "thinking_tokens": reasoning,  # same signal for now; scorer may split later
            "depth_score": None,  # not guessed from Hub metadata
        },
        "modalities": {
            # Text is true for text-generation and for VLMs that still take text.
            # `not pipeline` → True when the listing forgot pipeline_tag (our v1 filter
            # is already text-generation, so that is a safe default).
            "text": (
                not pipeline
                or pipeline in _TEXT_PIPELINES
                or "text" in pipeline
                or pipeline in {"image-text-to-text", "audio-text-to-text", "video-text-to-text"}
            ),
            "image": _has_any(tags, _IMAGE_HINTS),
            "audio": _has_any(tags, _AUDIO_HINTS),
            "video": _has_any(tags, _VIDEO_HINTS),
            "code": _has_any(tags, _CODE_HINTS),
            "tools": tools,
            "modality_width_score": None,  # scorer later
        },
        "context": {
            "max_tokens": _context_length(config),  # from config.json when present
            "context_score": None,
        },
        "agentic": {
            "function_calling": tools,  # same Hub signal as modalities.tools for now
            "tool_use": tools,
            "agent_score": None,
        },
        "benchmarks": {  # leaderboard join comes later
            "swe_bench": None,
            "gpqa": None,
            "mmlu": None,
        },
        "derived_scores": {  # width/depth profile comes later
            "depth_capacity": None,
            "width_capacity": None,
            "overall_profile": None,
        },
    }


def list_catalog_documents(limit: int = 5, pipeline_tag: str = "text-generation") -> list[dict]:
    """List popular Hub models and convert each to a catalog document."""
    api = HfApi()  # client; uses HF_TOKEN from the environment if you set one
    try:
        models = api.list_models(
            pipeline_tag=pipeline_tag,  # only this Hub task
            sort="downloads",  # most-downloaded first
            limit=limit,  # stop after N models
            expand=_EXPAND,  # extra fields on each ModelInfo
        )
    except TypeError:
        # Older huggingface_hub: list_models() has no expand= keyword.
        models = api.list_models(
            pipeline_tag=pipeline_tag,
            sort="downloads",
            limit=limit,
            cardData=True,  # old flag: include the model card YAML
            fetch_config=True,  # old flag: include config
        )
    # Convert the iterator of ModelInfo objects into a list of our JSON dicts.
    return [model_info_to_document(info) for info in models]


if __name__ == "__main__":
    # This block runs only for `python -m catalog.fetch`, not on `import catalog.fetch`.
    documents = list_catalog_documents(limit=5)  # five most-downloaded text models
    print(json.dumps(documents, indent=2))  # indent=2 makes nested JSON readable
