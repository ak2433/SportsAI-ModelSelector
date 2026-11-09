"""Fine-tune DistilBERT on one column of the prompt table.

Category (10 classes) is the default. Type (Simple / Complex) uses the same
entry point: ``python train_distilbert.py --target Type``.
"""

import argparse
import inspect
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from datasets import Dataset
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.utils.class_weight import compute_class_weight
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)

from data import load_splits

MODEL_NAME = "distilbert-base-uncased"
MAX_LENGTH = 512
OUTPUT_ROOT = Path(__file__).with_name("outputs")


def _tokenize(tokenizer):
    def tokenize(batch):
        return tokenizer(batch["Prompt"], truncation=True, max_length=MAX_LENGTH)

    return tokenize


def _metrics(eval_pred):
    logits, y = eval_pred
    pred = np.argmax(logits, axis=-1)
    return {
        "accuracy": accuracy_score(y, pred),
        "f1_macro": f1_score(y, pred, average="macro"),
    }


class WeightedTrainer(Trainer):
    def __init__(self, *args, class_weights: torch.Tensor, **kwargs):
        super().__init__(*args, **kwargs)
        self.class_weights = class_weights

    def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
        labels = inputs.pop("labels")
        outputs = model(**inputs)
        loss_fn = nn.CrossEntropyLoss(weight=self.class_weights.to(outputs.logits.device))
        loss = loss_fn(outputs.logits, labels)
        return (loss, outputs) if return_outputs else loss


def _training_arguments(**kwargs):
    params = inspect.signature(TrainingArguments.__init__).parameters
    if "eval_strategy" not in params and "evaluation_strategy" in params:
        kwargs["evaluation_strategy"] = kwargs.pop("eval_strategy")
    return TrainingArguments(**kwargs)


def _trainer_tokenizer_kw(tokenizer):
    params = inspect.signature(Trainer.__init__).parameters
    if "processing_class" in params:
        return {"processing_class": tokenizer}
    return {"tokenizer": tokenizer}


def train(target: str):
    train_df, val_df, test_df, label2id, id2label = load_splits(target)
    labels = [id2label[i] for i in range(len(id2label))]
    print(f"target={target} classes={len(labels)} train={len(train_df)} val={len(val_df)} test={len(test_df)}")

    weights = compute_class_weight(
        "balanced",
        classes=np.arange(len(labels)),
        y=train_df["label"].to_numpy(),
    )
    class_weights = torch.tensor(weights, dtype=torch.float)

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    tokenize = _tokenize(tokenizer)
    columns = ["Prompt", "label"]
    train_ds = Dataset.from_pandas(train_df[columns]).map(tokenize, batched=True)
    val_ds = Dataset.from_pandas(val_df[columns]).map(tokenize, batched=True)
    test_ds = Dataset.from_pandas(test_df[columns]).map(tokenize, batched=True)

    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME,
        num_labels=len(labels),
        id2label=id2label,
        label2id=label2id,
    )

    out = OUTPUT_ROOT / f"distilbert-{target.lower()}"
    args = _training_arguments(
        output_dir=str(out / "runs"),
        learning_rate=2e-5,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=32,
        num_train_epochs=4,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro",
        save_total_limit=2,
        seed=42,
        report_to="none",
        fp16=torch.cuda.is_available(),
    )

    trainer = WeightedTrainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=DataCollatorWithPadding(tokenizer),
        compute_metrics=_metrics,
        class_weights=class_weights,
        **_trainer_tokenizer_kw(tokenizer),
    )
    trainer.train()

    prediction = trainer.predict(test_ds)
    y_hat = prediction.predictions.argmax(axis=-1)
    print(classification_report(prediction.label_ids, y_hat, target_names=labels, digits=3))

    trainer.save_model(out)
    tokenizer.save_pretrained(out)
    print(f"saved {out}")


def main():
    parser = argparse.ArgumentParser(description="Fine-tune DistilBERT on a prompt label.")
    parser.add_argument("--target", default="Category", choices=["Category", "Type"])
    args = parser.parse_args()
    train(args.target)


if __name__ == "__main__":
    main()
