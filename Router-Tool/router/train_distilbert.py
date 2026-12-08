"""Fine-tune one DistilBERT checkpoint on both labels for every prompt."""

import argparse
import inspect
import json
from pathlib import Path

import numpy as np
import torch
from datasets import Dataset
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.utils.class_weight import compute_class_weight
from transformers import (
    AutoTokenizer,
    DataCollatorWithPadding,
    DistilBertConfig,
    Trainer,
    TrainingArguments,
    set_seed,
)

from data import LABEL_NAMES, load_splits
from multitask_model import DistilBertForPromptRouting
from routing_config import CATEGORIES, CHECKPOINT, COMPLEXITIES

MODEL_NAME = "distilbert-base-uncased"
DEFAULT_MAX_LENGTH = 256
TASKS = ("category", "complexity")


def tokenized_dataset(frame, tokenizer, max_length):
    dataset = Dataset.from_pandas(frame[["Prompt", *LABEL_NAMES]], preserve_index=False)

    def tokenize(batch):
        return tokenizer(batch["Prompt"], truncation=True, max_length=max_length)

    return dataset.map(tokenize, batched=True, remove_columns=["Prompt"])


def metrics(eval_pred):
    logits, labels = eval_pred
    result = {}
    for task, task_logits, actual, names in zip(TASKS, logits, labels, LABEL_NAMES.values()):
        predicted = task_logits.argmax(axis=-1)
        result[f"{task}_accuracy"] = accuracy_score(actual, predicted)
        result[f"{task}_f1_macro"] = f1_score(
            actual, predicted, labels=range(len(names)), average="macro", zero_division=0
        )
    result["mean_f1_macro"] = sum(result[f"{task}_f1_macro"] for task in TASKS) / len(TASKS)
    return result


def _training_arguments(**kwargs):
    params = inspect.signature(TrainingArguments.__init__).parameters
    if "eval_strategy" not in params and "evaluation_strategy" in params:
        kwargs["evaluation_strategy"] = kwargs.pop("eval_strategy")
    if "train_sampling_strategy" in params:
        kwargs["train_sampling_strategy"] = "group_by_length"
    elif "group_by_length" in params:
        kwargs["group_by_length"] = True
    return TrainingArguments(**kwargs)


def _trainer_tokenizer_kw(tokenizer):
    params = inspect.signature(Trainer.__init__).parameters
    if "processing_class" in params:
        return {"processing_class": tokenizer}
    return {"tokenizer": tokenizer}


def train(out: Path, epochs: int, max_length: int, batch_size: int):
    set_seed(42)
    train_df, val_df, test_df = load_splits()
    print(f"train={len(train_df)} validation={len(val_df)} test={len(test_df)}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    config = DistilBertConfig.from_pretrained(MODEL_NAME)
    config.prompt_categories = list(CATEGORIES)
    config.prompt_complexities = list(COMPLEXITIES)
    config.prompt_max_length = max_length
    if not 8 <= max_length <= config.max_position_embeddings:
        raise ValueError(f"--max-length must be between 8 and {config.max_position_embeddings}")
    train_ds, val_ds, test_ds = (
        tokenized_dataset(frame, tokenizer, max_length) for frame in (train_df, val_df, test_df)
    )
    model = DistilBertForPromptRouting.from_pretrained(MODEL_NAME, config=config)
    for task, (column, labels) in zip(TASKS, LABEL_NAMES.items()):
        weights = compute_class_weight("balanced", classes=np.arange(len(labels)), y=train_df[column].to_numpy())
        setattr(model, f"{task}_weights", torch.tensor(weights, dtype=torch.float32))

    args = _training_arguments(
        output_dir=str(out.with_name(f"{out.name}-runs")),
        learning_rate=2e-5,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        num_train_epochs=epochs,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="mean_f1_macro",
        greater_is_better=True,
        label_names=list(LABEL_NAMES),
        save_total_limit=1,
        save_only_model=True,
        seed=42,
        report_to="none",
        logging_steps=10,
        disable_tqdm=True,
        fp16=torch.cuda.is_available(),
    )

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=DataCollatorWithPadding(tokenizer),
        compute_metrics=metrics,
        **_trainer_tokenizer_kw(tokenizer),
    )
    trainer.train()

    prediction = trainer.predict(test_ds)
    for task, logits, actual, names in zip(TASKS, prediction.predictions, prediction.label_ids, LABEL_NAMES.values()):
        print(f"\n{task} test results")
        print(classification_report(
            actual, logits.argmax(axis=-1), labels=range(len(names)), target_names=names, digits=3, zero_division=0
        ))

    trainer.save_model(str(out))
    tokenizer.save_pretrained(str(out))
    (out / "test_metrics.json").write_text(json.dumps(prediction.metrics, indent=2) + "\n", encoding="utf-8")
    print(f"saved {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=CHECKPOINT)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--max-length", type=int, default=DEFAULT_MAX_LENGTH)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1 or not 8 <= args.max_length <= 512:
        parser.error("--epochs and --batch-size must be positive; --max-length must be 8–512")
    train(args.output, args.epochs, args.max_length, args.batch_size)


if __name__ == "__main__":
    main()
