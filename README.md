# SportsAI-ModelSelector

## Background/Motivation
Given: (reasoning complexity, evidence modality, latency sensitivity) and a set of quality and resource constraints, the goal is to develop a framework that identifies the cost-optimal LLM system architecture, spanning base model choice, inference strategy (zero-shot/few-shot/CoT), retrieval augmentation, fine-tuning, and harness complexity (single call vs. multi-step vs. multi-agent). 

Rather than benchmarking models in isolation, we'll define a small set of representative Sports AI tasks that cover the factors that actually influence architecture decisions. These tasks will draw on SportQA's three-tier difficulty structure, which ranges from factual recall to rules and tactics to multi-hop scenario reasoning (Xia et al., 2024), along with SportReason's multimodal evidence aggregation setting, which combines text, tables, and info boxes (Feng et al., 2025). Existing results already suggest that choosing a bigger or more general model is not always the best approach. For example, GPT-4's accuracy drops from 82% on factual questions to 47% on multi-hop reasoning (Xia et al., 2024). Agentic RAG systems also provide only marginal gains over standard RAG for multi-evidence retrieval, despite being much more expensive (Feng et al., 2025). These results suggest that architecture selection should be guided by a principled framework rather than relying on a default preference for larger, more general models.

## Overview of Plan and Milestones

### Preparation 
Create a group of sports analytics problems for our testing as we go along. Will add more later on.

### Part One
1. How do we determine reasoning complexity of a task?
2. How do we determine evidence modality of a task?
3. How do we determine how latency sensitive a given task is?

Build a Python script that can determine above criteria. This will be the foundation of the tool later on.

### Part Two
Can we find a way to rank a wide variety of models, both frontier and open source, on above criteria?

Create a dynamic database of models, using Hugging Face, with their corresponding width-depth-latency score
Write a script that determines width, depth, and latency score
Map task to LLM
Benchmark the system

### Part Three
1. Evidence: how do we decide whether to use "pretrained" llm data, RAG, or fine-tuning.
