"""Hugging Face metadata cards. Downloads configs and cards, not weights.

Each card JSON keeps architecture (parameters_total, parameters_active),
context max_tokens, modality flags, and reasoning keywords.
Does not add width ratings or depth/width scores.
"""

from __future__ import annotations

import json
import re
from typing import Any

from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.hf_api import ModelInfo


reasoning_keywords = [
    "reasoning",
    "reasoner",
    "reasoning model",
    "thinking",
    "thinker",
    "thinking model",
    "chain-of-thought",
    "chain of thought",
    "CoT",
    "multi-step reasoning",
    "multistep reasoning",
    "step-by-step reasoning",
    "step by step",
    "deliberation",
    "deliberative",
    "mathematical reasoning",
    "logical reasoning",
    "complex reasoning",
]


_IMAGE_HINTS = (
    "image-text-to-text",
    "image-to-text",
    "visual-question-answering",
    "vision",
    "multimodal",
    "vlm",
)

_AUDIO_HINTS = (
    "audio-text-to-text",
    "automatic-speech-recognition",
    "audio",
    "speech",
)

_VIDEO_HINTS = (
    "video-text-to-text",
    "video",
)

_CODE_HINTS = (
    "code",
    "code-generation",
)

_TOOL_HINTS = (
    "tool-use",
    "tools",
    "function-calling",
    "function_calling",
    "tool_call",
    "tool-calling",
)

_MOE_HINTS = (
    "moe",
    "mixtral",
)

_TEXT_PIPELINES = {
    "text-generation",
    "text2text-generation",
    "conversational",
    "summarization",
    "translation",
}

_EXPAND = [
    "tags",
    "safetensors",
    "cardData",
    "config",
    "pipeline_tag",
    "transformersInfo",
]


def _as_dict(value: Any) -> dict:
    if value is None:
        return {}

    if isinstance(value, dict):
        return value

    if hasattr(value, "to_dict"):
        return value.to_dict()

    return getattr(value, "__dict__", {}) or {}


def _tags(info: ModelInfo) -> set[str]:
    tags = {
        str(tag).lower()
        for tag in (info.tags or [])
    }

    if info.pipeline_tag:
        tags.add(info.pipeline_tag.lower())

    return tags


def _name_blob(info: ModelInfo) -> str:
    return info.id.lower()


def _has_any(
    haystack: str | set[str],
    needles: tuple[str, ...],
) -> bool:
    if isinstance(haystack, set):
        text = " ".join(haystack)
        return any(
            needle.lower() in haystack
            or needle.lower() in text
            for needle in needles
        )

    text = haystack.lower()
    return any(needle.lower() in text for needle in needles)


def format_param_count(count: int | None) -> str | None:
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

    try:
        return int(total) if total else None
    except (TypeError, ValueError):
        return None


def _name_param_sizes(
    info: ModelInfo,
) -> tuple[str | None, str | None]:
    """
    Parse:
        Qwen3-8B       -> ("8B", None)
        Qwen3-30B-A3B  -> ("30B", "3B")
        0.6B            -> ("0.6B", None)
    """

    match = re.search(
        r"(\d+(?:\.\d+)?)B-A(\d+(?:\.\d+)?)B",
        info.id,
        flags=re.IGNORECASE,
    )

    if match:
        return (
            f"{match.group(1)}B",
            f"{match.group(2)}B",
        )

    match = re.search(
        r"(\d+(?:\.\d+)?)B",
        info.id,
        flags=re.IGNORECASE,
    )

    if match:
        return f"{match.group(1)}B", None

    return None, None


def _config_active_params(config: dict) -> str | None:
    """
    Best-effort extraction of active parameter count.

    Different model families use different metadata names, so this
    intentionally checks several possibilities.
    """

    keys = (
        "num_active_parameters",
        "active_parameters",
        "active_params",
        "num_active_params",
        "parameters_active",
    )

    for key in keys:
        value = config.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

        if isinstance(value, (int, float)) and value > 0:
            return format_param_count(int(value))

    # Some configs put model metadata under text_config/model_config.
    for nested_key in ("model_config", "text_config"):
        nested = config.get(nested_key)

        if isinstance(nested, dict):
            result = _config_active_params(nested)

            if result:
                return result

    return None


def _download_transformers_config(model_id: str) -> dict:
    try:
        path = hf_hub_download(
            repo_id=model_id,
            filename="config.json",
        )

        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)

    except Exception:
        return {}

    return data if isinstance(data, dict) else {}


def _model_config(info: ModelInfo) -> dict:
    raw = _as_dict(info.config)

    if "model_config" in raw and isinstance(
        raw["model_config"],
        dict,
    ):
        raw = {
            **raw,
            **raw["model_config"],
        }

    downloaded = _download_transformers_config(info.id)

    merged = {
        **raw,
        **downloaded,
    }

    if (
        "tokenizer_config" in raw
        and "tokenizer_config" not in downloaded
    ):
        merged["tokenizer_config"] = raw["tokenizer_config"]

    return merged


def _chat_template(config: dict) -> str:
    tokenizer_config = config.get("tokenizer_config") or {}

    if isinstance(tokenizer_config, dict):
        return str(
            tokenizer_config.get("chat_template") or ""
        )

    return ""


def _context_length(config: dict) -> int | None:
    """
    Look for common Transformers context-length fields.
    """

    keys = (
        "max_position_embeddings",
        "max_seq_len",
        "max_sequence_length",
        "seq_length",
        "n_positions",
        "model_max_length",
        "max_context_length",
        "context_length",
    )

    # First check top-level config.
    for key in keys:
        value = config.get(key)

        if isinstance(value, int) and value > 0:
            return value

    # Some multimodal configs nest the text config.
    for nested_key in (
        "text_config",
        "model_config",
    ):
        nested = config.get(nested_key)

        if isinstance(nested, dict):
            result = _context_length(nested)

            if result:
                return result

    return None


def _card_text(info: ModelInfo) -> str:
    """
    Convert Hub cardData into searchable text.

    This is useful because reasoning/tool-use information is
    frequently present in model-card YAML rather than tags.
    """

    card_data = _as_dict(
        getattr(info, "card_data", None)
        or getattr(info, "cardData", None)
    )

    try:
        return json.dumps(
            card_data,
            ensure_ascii=False,
            default=str,
        ).lower()
    except Exception:
        return str(card_data).lower()


def _reasoning_text(
    info: ModelInfo,
    tags: set[str],
    config: dict,
) -> str:
    """
    Build one normalized blob containing the metadata we want
    to search for reasoning terminology.
    """

    template = _chat_template(config)

    parts = [
        info.id,
        " ".join(tags),
        template,
        _card_text(info),
    ]

    # Include config because some model families expose
    # reasoning-related metadata there.
    try:
        parts.append(
            json.dumps(
                config,
                ensure_ascii=False,
                default=str,
            )
        )
    except Exception:
        pass

    return "\n".join(parts).lower()


def _reasoning_keywords_found(
    info: ModelInfo,
    tags: set[str],
    config: dict,
) -> list[str]:
    """
    Return the actual reasoning keywords detected.

    This gives you more information than a simple boolean.
    """

    text = _reasoning_text(
        info,
        tags,
        config,
    )

    found = []

    for keyword in reasoning_keywords:
        # A substring match for "CoT" also matched unrelated words such as "scotland".
        if re.search(rf"(?<![a-z0-9]){re.escape(keyword.lower())}(?![a-z0-9])", text):
            found.append(keyword)

    return found


def _is_reasoning(
    info: ModelInfo,
    tags: set[str],
    config: dict,
) -> bool:
    return bool(
        _reasoning_keywords_found(
            info,
            tags,
            config,
        )
    )


def _uses_tools(
    info: ModelInfo,
    tags: set[str],
    config: dict,
) -> bool:
    template = _chat_template(config).lower()

    # Chat template is the strongest signal because it can explicitly
    # define tools/tool calls.
    if any(
        marker in template
        for marker in (
            "tool_call",
            "tool_calls",
            "<tools>",
            "tools",
            "function_call",
            "function_calls",
        )
    ):
        return True

    # Hub tags.
    if _has_any(tags, _TOOL_HINTS):
        return True

    # Search model-card metadata.
    card_text = _card_text(info)

    if _has_any(
        card_text,
        _TOOL_HINTS,
    ):
        return True

    # Config-level indicators.
    tool_keys = (
        "tool_calling",
        "tool_use",
        "supports_tools",
        "supports_tool_calling",
        "function_calling",
    )

    for key in tool_keys:
        value = config.get(key)

        if value is True:
            return True

    return False


def _architecture_type(
    info: ModelInfo,
    config: dict,
    tags: set[str],
) -> str:
    if (
        _has_any(tags, _MOE_HINTS)
        or _has_any(_name_blob(info), _MOE_HINTS)
    ):
        return "moe"

    if re.search(
        r"\d+B-A\d+",
        info.id,
        flags=re.IGNORECASE,
    ):
        return "moe"

    for key in (
        "num_local_experts",
        "num_experts",
        "n_routed_experts",
        "moe_num_experts",
    ):
        if config.get(key):
            return "moe"

    architectures = config.get("architectures") or []

    if any(
        "moe" in str(architecture).lower()
        for architecture in architectures
    ):
        return "moe"

    return "dense"


def _family(
    info: ModelInfo,
    config: dict,
) -> str | None:
    model_type = config.get("model_type")

    if isinstance(model_type, str) and model_type.strip():
        return model_type.replace("_", "-")

    architectures = config.get("architectures") or []

    if architectures:
        name = re.sub(
            r"For[A-Z].*$",
            "",
            str(architectures[0]),
        )

        if name.lower() not in {
            "auto",
            "automodel",
        }:
            return name

    transformers_info = getattr(
        info,
        "transformers_info",
        None,
    )

    if transformers_info is not None:
        arch = (
            getattr(
                transformers_info,
                "model_type",
                None,
            )
            or getattr(
                transformers_info,
                "auto_model",
                None,
            )
        )

        if arch:
            name = re.sub(
                r"For[A-Z].*$",
                "",
                str(arch),
            )

            if name.lower() not in {
                "auto",
                "automodel",
            }:
                return name

    if "/" in info.id:
        return info.id.split("/", 1)[0]

    return None


def model_info_to_document(info: ModelInfo) -> dict:
    tags = _tags(info)
    config = _model_config(info)

    reasoning_keywords_found = _reasoning_keywords_found(
        info,
        tags,
        config,
    )

    reasoning = bool(reasoning_keywords_found)
    tools = _uses_tools(
        info,
        tags,
        config,
    )

    pipeline = (
        info.pipeline_tag or ""
    ).lower()

    name_total, name_active = _name_param_sizes(info)

    # Exact parameter count from safetensors metadata first.
    parameters_total = (
        format_param_count(
            _param_total(info)
        )
        or name_total
    )

    # Active parameters:
    # 1. Explicit config metadata
    # 2. MoE naming such as 30B-A3B
    parameters_active = (
        _config_active_params(config)
        or name_active
    )

    return {
        "model": info.id,

        "architecture": {
            "family": _family(
                info,
                config,
            ),
            "parameters_total": parameters_total,
            "parameters_active": parameters_active,
            "architecture_type": _architecture_type(
                info,
                config,
                tags,
            ),
        },

        "reasoning": {
            "reasoning_mode": reasoning,
            "reasoning_keywords": reasoning_keywords_found,
        },

        "modalities": {
            "text": (
                not pipeline
                or pipeline in _TEXT_PIPELINES
                or "text" in pipeline
                or pipeline in {
                    "image-text-to-text",
                    "audio-text-to-text",
                    "video-text-to-text",
                }
            ),

            "image": _has_any(
                tags,
                _IMAGE_HINTS,
            ),

            "audio": _has_any(
                tags,
                _AUDIO_HINTS,
            ),

            "video": _has_any(
                tags,
                _VIDEO_HINTS,
            ),

            "code": _has_any(
                tags,
                _CODE_HINTS,
            ),

            "tools": tools,
        },

        "context": {
            "max_tokens": _context_length(config),
        },

        "agentic": {
            "function_calling": tools,
            "tool_use": tools,
        },
    }


def fetch_model_document(model_id: str) -> dict:
    """Fetch metadata for a known Hub ID without downloading weights."""
    info = HfApi().model_info(model_id, expand=_EXPAND, timeout=15)
    if info.id.casefold() != model_id.casefold():
        raise ValueError(f"{model_id} resolved to a different Hub repository: {info.id}")
    return model_info_to_document(info)


def list_catalog_documents(
    limit: int = 5,
    pipeline_tag: str = "text-generation",
) -> list[dict]:
    api = HfApi()

    try:
        models = api.list_models(
            pipeline_tag=pipeline_tag,
            sort="downloads",
            limit=limit,
            expand=_EXPAND,
        )

    except TypeError:
        models = api.list_models(
            pipeline_tag=pipeline_tag,
            sort="downloads",
            limit=limit,
            cardData=True,
            fetch_config=True,
        )

    documents: list[dict] = []
    for info in models:
        try:
            documents.append(model_info_to_document(info))
        except Exception:
            continue
    return documents
