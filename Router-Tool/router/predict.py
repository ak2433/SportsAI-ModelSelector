"""Predict both routing labels with one local DistilBERT checkpoint."""

import argparse
from pathlib import Path

import torch
from transformers import AutoTokenizer, DistilBertConfig

from multitask_model import DistilBertForPromptRouting
from routing_config import CATEGORIES, CHECKPOINT, COMPLEXITIES


def load_classifier(checkpoint: Path = CHECKPOINT):
    if not (checkpoint / "config.json").is_file():
        raise ValueError(f"Missing multi-head checkpoint at {checkpoint}. Run train_distilbert.py first.")
    config = DistilBertConfig.from_pretrained(checkpoint, local_files_only=True)
    if (
        tuple(getattr(config, "prompt_categories", ())) != CATEGORIES
        or tuple(getattr(config, "prompt_complexities", ())) != COMPLEXITIES
        or not isinstance(getattr(config, "prompt_max_length", None), int)
        or not 8 <= config.prompt_max_length <= config.max_position_embeddings
    ):
        raise ValueError(f"{checkpoint} is not a compatible multi-head checkpoint. Run train_distilbert.py.")
    model, loading = DistilBertForPromptRouting.from_pretrained(
        checkpoint, config=config, local_files_only=True, output_loading_info=True
    )
    if loading["missing_keys"]:
        raise ValueError(f"Incomplete multi-head checkpoint at {checkpoint}. Run train_distilbert.py.")
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    model.eval()
    return tokenizer, model


def _prediction(logits, labels) -> tuple[str, float]:
    probs = logits[0].softmax(dim=-1)
    label_id = int(probs.argmax())
    return labels[label_id], float(probs[label_id])


@torch.inference_mode()
def classify(text: str, tokenizer, model) -> tuple[tuple[str, float], tuple[str, float]]:
    config = model.config
    tokens = tokenizer(text, return_tensors="pt", truncation=True, max_length=config.prompt_max_length)
    # Some Transformers versions reload the tokenizer with BERT segment IDs.
    # The DistilBERT encoder only consumes input IDs and the attention mask.
    inputs = {name: tokens[name].to(model.device) for name in ("input_ids", "attention_mask") if name in tokens}
    outputs = model(**inputs)
    return (
        _prediction(outputs.category_logits, config.prompt_categories),
        _prediction(outputs.complexity_logits, config.prompt_complexities),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", required=True)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    args = parser.parse_args()
    try:
        category, complexity = classify(args.text, *load_classifier(args.checkpoint))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    for head, (label, probability) in (("category", category), ("complexity", complexity)):
        print(f"{head}\t{label}\t{probability:.3f}")


if __name__ == "__main__":
    main()
