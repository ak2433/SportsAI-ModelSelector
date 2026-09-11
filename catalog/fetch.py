"""Pull Hugging Face Hub metadata into catalog documents.

This module does not write to SQLite and does not invent scores. Unknown
fields stay null. Run:

    python -m catalog.fetch
"""

from __future__ import annotations

import json
import re
from typing import Any

from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.hf_api import ModelInfo

# Metadata we need from each Hub listing. `expand` returns only these fields
# plus `id` — cheaper than downloading the repo.
_EXPAND = [
    "tags",
    "safetensors",
    "cardData",
    "config",
    "pipeline_tag",
    "transformersInfo",
]

_REASONING_TAG_HINTS = (
    "reasoning",
    "thinking",
    "chain-of-thought",
    "cot",
    "reasoner",
)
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
_IMAGE_HINTS = (
    "image-text-to-text",
    "image-to-text",
    "visual-question-answering",
    "vision",
    "multimodal",
    "vlm",
)
_AUDIO_HINTS = ("audio-text-to-text", "automatic-speech-recognition", "audio", "speech")
_VIDEO_HINTS = ("video-text-to-text", "video")
_CODE_HINTS = ("code", "code-generation")
_TOOL_HINTS = ("tool-use", "tools", "function-calling", "function_calling", "tool_call")
_MOE_HINTS = ("moe", "mixtral")
_TEXT_PIPELINES = {
    "text-generation",
    "text2text-generation",
    "conversational",
    "summarization",
    "translation",
}


def _as_dict(value: Any) -> dict:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return getattr(value, "__dict__", {}) or {}


def _tags(info: ModelInfo) -> set[str]:
    tags = [str(t).lower() for t in (info.tags or [])]
    if info.pipeline_tag:
        tags.append(info.pipeline_tag.lower())
    return set(tags)


def _name_blob(info: ModelInfo) -> str:
    return info.id.lower()


def _has_any(haystack: str | set[str], needles: tuple[str, ...]) -> bool:
    if isinstance(haystack, set):
        text = " ".join(haystack)
        return any(n in haystack or n in text for n in needles)
    return any(n in haystack for n in needles)


def format_param_count(count: int | None) -> str | None:
    """Turn 27_000_000_000 into '27B'. Returns None if we have no count."""
    if count is None or count <= 0:
        return None
    if count >= 1_000_000_000:
        billions = count / 1_000_000_000
        if billions >= 10 or abs(billions - round(billions)) < 0.05:
            return f"{round(billions)}B"
        return f"{billions:.1f}B"
    if count >= 1_000_000:
        millions = count / 1_000_000
        if millions >= 10 or abs(millions - round(millions)) < 0.05:
            return f"{round(millions)}M"
        return f"{millions:.1f}M"
    return str(count)


def _param_total(info: ModelInfo) -> int | None:
    safetensors = info.safetensors
    if safetensors is None:
        return None
    total = getattr(safetensors, "total", None)
    if total is None and isinstance(safetensors, dict):
        total = safetensors.get("total")
    return int(total) if total else None


def _name_param_sizes(info: ModelInfo) -> tuple[str | None, str | None]:
    """Read sizes from names like Qwen3-Coder-30B-A3B (total 30B, active 3B)."""
    match = re.search(
        r"(\d+(?:\.\d+)?)B-A(\d+(?:\.\d+)?)B",
        info.id,
        flags=re.IGNORECASE,
    )
    if match:
        return f"{match.group(1)}B", f"{match.group(2)}B"
    match = re.search(r"(\d+(?:\.\d+)?)B", info.id, flags=re.IGNORECASE)
    if match:
        return f"{match.group(1)}B", None
    return None, None


def _download_transformers_config(model_id: str) -> dict:
    """Hub list `config` omits context length; config.json has max_position_embeddings.

    Gated or GGUF-only repos often have no config.json — return {} and leave
    those fields null instead of crashing.
    """
    try:
        path = hf_hub_download(repo_id=model_id, filename="config.json")
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _model_config(info: ModelInfo) -> dict:
    """Merge Hub metadata with config.json when the listing is incomplete."""
    raw = _as_dict(info.config)
    if "model_config" in raw and isinstance(raw["model_config"], dict):
        raw = {**raw, **raw["model_config"]}
    downloaded = _download_transformers_config(info.id)
    merged = {**raw, **downloaded}
    if "tokenizer_config" in raw and "tokenizer_config" not in downloaded:
        merged["tokenizer_config"] = raw["tokenizer_config"]
    return merged


def _chat_template(config: dict) -> str:
    tokenizer_config = config.get("tokenizer_config") or {}
    if isinstance(tokenizer_config, dict):
        return str(tokenizer_config.get("chat_template") or "")
    return ""


def _context_length(config: dict) -> int | None:
    for key in (
        "max_position_embeddings",
        "max_seq_len",
        "max_sequence_length",
        "seq_length",
        "n_positions",
        "model_max_length",
    ):
        value = config.get(key)
        if isinstance(value, int) and value > 0:
            return value
    return None


def _architecture_type(info: ModelInfo, config: dict, tags: set[str]) -> str:
    if _has_any(tags, _MOE_HINTS) or _has_any(_name_blob(info), _MOE_HINTS):
        return "moe"
    if re.search(r"\d+B-A\d+", info.id, flags=re.IGNORECASE):
        return "moe"
    for key in ("num_local_experts", "num_experts", "n_routed_experts", "moe_num_experts"):
        if config.get(key):
            return "moe"
    architectures = config.get("architectures") or []
    if any("moe" in str(a).lower() for a in architectures):
        return "moe"
    return "dense"


def _family(info: ModelInfo, config: dict) -> str | None:
    model_type = config.get("model_type")
    if isinstance(model_type, str) and model_type.strip():
        return model_type.replace("_", "-")
    architectures = config.get("architectures") or []
    if architectures:
        name = re.sub(r"For[A-Z].*$", "", str(architectures[0]))
        if name.lower() not in {"auto", "automodel"}:
            return name
    transformers_info = getattr(info, "transformers_info", None)
    if transformers_info is not None:
        arch = getattr(transformers_info, "model_type", None) or getattr(
            transformers_info, "auto_model", None
        )
        if arch:
            name = re.sub(r"For[A-Z].*$", "", str(arch))
            if name.lower() not in {"auto", "automodel"}:
                return name
    if "/" in info.id:
        return info.id.split("/", 1)[0]
    return None


def _is_reasoning(info: ModelInfo, tags: set[str], config: dict) -> bool:
    template = _chat_template(config).lower()
    if "<think>" in template or "reasoning_content" in template:
        return True
    return _has_any(tags, _REASONING_TAG_HINTS) or _has_any(_name_blob(info), _REASONING_NAME_HINTS)


def _uses_tools(tags: set[str], config: dict) -> bool:
    template = _chat_template(config).lower()
    if "tool_call" in template or "<tools>" in template:
        return True
    return _has_any(tags, _TOOL_HINTS)


def model_info_to_document(info: ModelInfo) -> dict:
    """Map one Hub ModelInfo object onto the catalog JSON schema.

    Scores and benchmarks stay null: those come from a later scorer, not Hub tags.
    """
    tags = _tags(info)
    config = _model_config(info)
    reasoning = _is_reasoning(info, tags, config)
    tools = _uses_tools(tags, config)
    pipeline = (info.pipeline_tag or "").lower()
    name_total, name_active = _name_param_sizes(info)
    parameters_total = format_param_count(_param_total(info)) or name_total

    return {
        "model": info.id,
        "architecture": {
            "family": _family(info, config),
            "parameters_total": parameters_total,
            "parameters_active": name_active,
            "architecture_type": _architecture_type(info, config, tags),
        },
        "reasoning": {
            "reasoning_mode": reasoning,
            "thinking_tokens": reasoning,
            "depth_score": None,
        },
        "modalities": {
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
            "modality_width_score": None,
        },
        "context": {
            "max_tokens": _context_length(config),
            "context_score": None,
        },
        "agentic": {
            "function_calling": tools,
            "tool_use": tools,
            "agent_score": None,
        },
        "benchmarks": {
            "swe_bench": None,
            "gpqa": None,
            "mmlu": None,
        },
        "derived_scores": {
            "depth_capacity": None,
            "width_capacity": None,
            "overall_profile": None,
        },
    }


def list_catalog_documents(limit: int = 5, pipeline_tag: str = "text-generation") -> list[dict]:
    """List popular Hub models and convert each to a catalog document."""
    api = HfApi()
    try:
        models = api.list_models(
            pipeline_tag=pipeline_tag,
            sort="downloads",
            limit=limit,
            expand=_EXPAND,
        )
    except TypeError:
        # Older huggingface_hub: no `expand=` argument.
        models = api.list_models(
            pipeline_tag=pipeline_tag,
            sort="downloads",
            limit=limit,
            cardData=True,
            fetch_config=True,
        )
    return [model_info_to_document(info) for info in models]


if __name__ == "__main__":
    documents = list_catalog_documents(limit=5)
    print(json.dumps(documents, indent=2))
