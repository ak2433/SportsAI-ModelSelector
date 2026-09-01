# SportsAI-ModelSelector

## Background/Motivation
Given: (reasoning complexity, evidence modality, latency sensitivity) and a set of quality and resource constraints, the goal is to develop a framework that identifies the cost-optimal LLM system architecture, spanning base model choice, inference strategy (zero-shot/few-shot/CoT), retrieval augmentation, fine-tuning, and harness complexity (single call vs. multi-step vs. multi-agent). 

Rather than benchmarking models in isolation, we'll define a small set of representative Sports AI tasks that cover the factors that actually influence architecture decisions. These tasks will draw on SportQA's three-tier difficulty structure, which ranges from factual recall to rules and tactics to multi-hop scenario reasoning (Xia et al., 2024), along with SportReason's multimodal evidence aggregation setting, which combines text, tables, and infoboxes (Feng et al., 2025). Existing results already suggest that choosing a bigger or more general model is not always the best approach. For example, GPT-4's accuracy drops from 82% on factual questions to 47% on multi-hop reasoning (Xia et al., 2024). Agentic RAG systems also provide only marginal gains over standard RAG for multi-evidence retrieval, despite being much more expensive (Feng et al., 2025). These results suggest that architecture selection should be guided by a principled framework rather than relying on a default preference for larger, more general models.

## Overview of Plan and Milestones

### Preperation 
Create a group of sports analytics problems for our testing as we go along. Will add more later on.

### Part One
1. How do we determine reasoning complexity of a task?
2. How do we determine evidence modality of a task?
3. How do we determine how latency sensitive a given task is?

Build a Python script that can determine above criteria. This will be the foundation of the tool later on.

### Part Two

1. Can we find a way to rank a wide variety of models, both frontier and open source, on solving complex problems?
2. Can we find a way to rank a wide variety of models based off modality?
3. Evidence: how do we decide wether to use "pretrained" llm data, RAG, or finetuning.

Build a script that ranks models on complex problem solving.
Build a script that ranks models on modality.
Run some sort of test for evidence.

### Part Three