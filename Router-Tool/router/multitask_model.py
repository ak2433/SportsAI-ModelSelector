"""A shared DistilBERT encoder with independent category and complexity heads."""

from dataclasses import dataclass

import torch
from torch import nn
from torch.nn import functional as F
from transformers import DistilBertModel, DistilBertPreTrainedModel
from transformers.utils import ModelOutput


@dataclass
class PromptClassifierOutput(ModelOutput):
    loss: torch.Tensor | None = None
    category_logits: torch.Tensor | None = None
    complexity_logits: torch.Tensor | None = None


class DistilBertForPromptRouting(DistilBertPreTrainedModel):
    # Each loss already averages its own batch with class weights.
    accepts_loss_kwargs = False

    def __init__(self, config):
        super().__init__(config)
        self.distilbert = DistilBertModel(config)
        self.category_head = self._head(len(config.prompt_categories))
        self.complexity_head = self._head(len(config.prompt_complexities))
        self.register_buffer("category_weights", None, persistent=False)
        self.register_buffer("complexity_weights", None, persistent=False)
        self.post_init()

    def _head(self, num_labels):
        return nn.Sequential(
            nn.Linear(self.config.dim, self.config.dim),
            nn.ReLU(),
            nn.Dropout(self.config.seq_classif_dropout),
            nn.Linear(self.config.dim, num_labels),
        )

    def forward(self, input_ids=None, attention_mask=None, category_labels=None, complexity_labels=None):
        encoded = self.distilbert(input_ids=input_ids, attention_mask=attention_mask, return_dict=True)
        pooled = encoded.last_hidden_state[:, 0]
        category_logits = self.category_head(pooled)
        complexity_logits = self.complexity_head(pooled)
        loss = None
        if category_labels is not None and complexity_labels is not None:
            category_loss = F.cross_entropy(category_logits, category_labels, weight=self.category_weights)
            complexity_loss = F.cross_entropy(complexity_logits, complexity_labels, weight=self.complexity_weights)
            loss = (category_loss + complexity_loss) / 2
        return PromptClassifierOutput(loss=loss, category_logits=category_logits, complexity_logits=complexity_logits)
