# Framework for Estimating Task Complexity (Width & Depth)

This framework provides a repeatable, structured scoring system to estimate the **Width** (capability breadth) and **Depth** (sequential reasoning length) of a task before deploying it to a Large Language Model (LLM).

---

## 1. Estimating Depth (Sequential Reasoning Length)
Depth measures the number of consecutive, dependent inference steps required to go from the input to the correct output. An LLM cannot parallelize these steps; they must be executed sequentially.

### Scoring Rubric
Choose the highest tier that applies to your task:

| Score | Tier Name | Operational Definition / Example |
| :--- | :--- | :--- |
| **1** | **Direct Mapping** | Input to output requires zero intermediate logic or calculation.<br>*Example: "Translate this sentence to French" or "Extract the name from this email."* |
| **2** | **Single-Step Pivot** | Requires one intermediate logical jump, extraction, or transformation before producing the final answer.<br>*Example: "Find the age of the CEO of Company X" (Step 1: Find CEO name; Step 2: Look up age).* |
| **3** | **Linear Chain (Short)** | Requires 3 to 5 highly dependent steps. Step C depends entirely on Step B, which depends on Step A.<br>*Example: Basic math word problems or parsing a short, multi-clause legal rule.* |
| **4** | **Iterative Loop / Refinement** | Requires generating a draft, testing it against criteria, finding errors, and modifying the path.<br>*Example: Writing a complex code script, running test cases, and fixing bugs.* |
| **5** | **Deep Tree Search** | Highly open-ended or adversarial scenarios where multiple future branching paths must be anticipated and pruned.<br>*Example: Strategic chess analysis, long-horizon planning, or optimizing a highly constrained logistical schedule.* |

---

## 2. Estimating Width (Capability Breadth)
Width measures the diversity of skills, contexts, domains, and competing constraints that must be actively held in memory or evaluated simultaneously at any single step.

### Scoring Rubric
Add **+1 point** for each of the following dimensions that your task demands:

*   [ ] **Multi-Domain Synthesis (+1):** Does the task require combining disparate fields of knowledge simultaneously? *(e.g., assessing a medical legal case requires deep clinical + legal knowledge).*
*   [ ] **Constraint Density (+1):** Are there multiple strict, non-negotiable formatting or logical rules? *(e.g., "Write a poem, exactly 14 lines, in iambic pentameter, about quantum physics, without using the letter 'e'").*
*   [ ] **Contextual Noise / High Volume (+1):** Must the model sift through a vast input context containing relevant information hidden amidst massive irrelevant noise?
*   [ ] **Perspective / Persona Juggling (+1):** Does the step require evaluating an answer from multiple conflicting viewpoints or stakeholder positions?
*   [ ] **Ambiguity Resolution (+1):** Does the input contain highly conflicting, subjective, or incomplete data that forces the model to weigh probabilities and make a judgment call?

**Total Width Score calculation:** Count the total checkboxes checked (Minimum: 1, Maximum: 5).

---

## 3. Complexity Matrix & LLM Selection Architecture

Once you have calculated your **Depth Score (1-5)** and **Width Score (1-5)**, use the matrix below to classify your task and determine the appropriate LLM architecture:

```
    Depth 5 |   [High Depth / Low Width]          [Extreme Complexity]
            |   Target: Deep reasoning models     Target: Multi-agent systems,
            |   with heavy token-budgets.         advanced verification loops.
            |
    Depth 3 |   [Low Complexity]                  [Low Depth / High Width]
            |   Target: Fast, standard,           Target: Frontier frontier models,
            |   or fine-tuned small models.       retrieval-augmented generation (RAG).
    Depth 1 |____________________________________________________________
            0                   Width 3                     Width 5
```

### Strategic Guidelines
*   **Low Depth (1-2) / Low Width (1-2):** Ideal for **Standard Frontier Models** or specialized small language models (SLMs). Chain-of-Thought (CoT) is usually unnecessary and adds waste.
*   **High Depth (4-5) / Low Width (1-2):** Requires **Deep-Thinking / Reasoning Models** (e.g., OpenAI o1/o3, DeepSeek-R1). These tasks scale with *inference compute time*.
*   **Low Depth (1-2) / High Width (4-5):** Requires **Massive Context Windows & High Top-1 Accuracy** (e.g., Gemini Pro, Claude 3.5 Sonnet). Benefit greatly from structured prompt engineering, clear few-shot examples, and robust system routing.
*   **High Depth (4-5) / High Width (4-5):** Exceeds the raw capacity of a single prompt-response window. Requires **Multi-Agent Systems** where the problem space is broken down, managed by a supervisor agent, and verified via independent programmatic or LLM loops.