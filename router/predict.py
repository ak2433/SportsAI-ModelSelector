"""Classify one prompt with a saved DistilBERT checkpoint."""

import argparse
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

DEFAULT_CHECKPOINT = Path(__file__).with_name("outputs") / "distilbert-category"
MAX_LENGTH = 512


def load_classifier(checkpoint: Path):
    tokenizer = AutoTokenizer.from_pretrained(checkpoint)
    model = AutoModelForSequenceClassification.from_pretrained(checkpoint)
    model.eval()
    return tokenizer, model


def classify(text: str, tokenizer, model) -> tuple[str, float]:
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=MAX_LENGTH)
    inputs = {name: tensor.to(model.device) for name, tensor in inputs.items()}
    with torch.no_grad():
        logits = model(**inputs).logits
    probs = torch.softmax(logits, dim=-1)[0]
    label_id = int(probs.argmax())
    id2label = model.config.id2label
    label = id2label.get(label_id, id2label.get(str(label_id)))
    return label, float(probs[label_id])


def main():
    parser = argparse.ArgumentParser(description="Label a prompt with a saved DistilBERT.")
    parser.add_argument("--text", required=True)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    args = parser.parse_args()
    tokenizer, model = load_classifier(args.checkpoint)
    label, probability = classify(args.text, tokenizer, model)
    print(f"{label}\t{probability:.3f}")


if __name__ == "__main__":
    main()
