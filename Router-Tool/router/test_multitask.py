import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
import torch
from torch.nn import functional as F
from transformers import DistilBertConfig

from data import LABEL_NAMES, load_splits
from multitask_model import DistilBertForPromptRouting
from predict import classify, load_classifier
from routing_config import CATEGORIES, COMPLEXITIES
from train_distilbert import metrics


def tiny_config():
    config = DistilBertConfig(
        vocab_size=16, dim=16, hidden_dim=32, n_layers=1, n_heads=2,
        max_position_embeddings=32,
    )
    config.prompt_categories = list(CATEGORIES)
    config.prompt_complexities = list(COMPLEXITIES)
    config.prompt_max_length = 16
    return config


class MultitaskTests(unittest.TestCase):
    def test_split_is_deterministic_disjoint_and_has_all_label_pairs(self):
        splits = load_splits()
        self.assertEqual(sum(len(frame) for frame in splits), 1001)
        seen = set()
        pairs = {(cat, kind) for cat in range(len(CATEGORIES)) for kind in range(len(COMPLEXITIES))}
        for frame, repeated in zip(splits, load_splits()):
            indexes = set(frame.index)
            self.assertFalse(seen & indexes)
            seen |= indexes
            self.assertEqual(set(frame[list(LABEL_NAMES)].itertuples(index=False, name=None)), pairs)
            self.assertEqual(list(frame.index), list(repeated.index))

    def test_one_encoder_pass_and_both_heads_contribute_to_training(self):
        model = DistilBertForPromptRouting(tiny_config())
        encoder_calls = []
        model.distilbert.register_forward_hook(lambda *_: encoder_calls.append(True))
        category = torch.tensor([0, 3])
        complexity = torch.tensor([0, 1])
        model.category_weights = torch.tensor([2., 1., 1., 1., 1.])
        model.complexity_weights = torch.tensor([1., 2.])
        outputs = model(torch.tensor([[1, 2, 3], [1, 4, 5]]),
                        category_labels=category, complexity_labels=complexity)
        self.assertEqual(len(encoder_calls), 1)
        self.assertEqual(outputs.category_logits.shape, (2, 5))
        self.assertEqual(outputs.complexity_logits.shape, (2, 2))
        expected = (
            F.cross_entropy(outputs.category_logits, category, weight=model.category_weights)
            + F.cross_entropy(outputs.complexity_logits, complexity, weight=model.complexity_weights)
        ) / 2
        torch.testing.assert_close(outputs.loss, expected)
        outputs.loss.backward()
        for parameter in (model.distilbert.embeddings.word_embeddings.weight,
                          model.category_head[-1].weight, model.complexity_head[-1].weight):
            self.assertGreater(torch.count_nonzero(parameter.grad).item(), 0)

    def test_checkpoint_round_trip_loads_both_heads_and_training_length(self):
        model = DistilBertForPromptRouting(tiny_config()).eval()
        tokenizer = Mock(return_value={"input_ids": torch.tensor([[1, 2, 3]])})
        expected = classify("example", tokenizer, model)
        tokenizer.return_value["token_type_ids"] = torch.zeros((1, 3), dtype=torch.long)
        with TemporaryDirectory() as directory:
            path = Path(directory)
            model.save_pretrained(path)
            with patch("predict.AutoTokenizer.from_pretrained", return_value=tokenizer):
                result = classify("example", *load_classifier(path))
            self.assertEqual(result, expected)
            tokenizer.assert_called_with("example", return_tensors="pt", truncation=True, max_length=16)

            DistilBertConfig().save_pretrained(path)
            with self.assertRaisesRegex(ValueError, "not a compatible multi-head checkpoint"):
                load_classifier(path)

    def test_validation_metrics_evaluate_each_head_separately(self):
        logits = (np.eye(5), np.array([[1, 0], [1, 0], [1, 0], [0, 1], [1, 0]]))
        labels = (np.arange(5), np.array([0, 1, 0, 1, 0]))
        result = metrics((logits, labels))
        self.assertEqual(result["category_accuracy"], 1)
        self.assertEqual(result["complexity_accuracy"], 0.8)
        self.assertEqual(result["mean_f1_macro"], (1 + result["complexity_f1_macro"]) / 2)


if __name__ == "__main__":
    unittest.main()
