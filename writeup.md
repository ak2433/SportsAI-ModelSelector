# Model Routing Reading and Prototype Writeup

### Antony Klar and Oles Spodin

## Width vs Depth

First learned about model width vs depth.

**Depth:** direct mapping, single-step pivot, linear chain, iterative loop/refinement, deep tree search

**Width** (seems a bit less concrete): multi-domain synthesis, constraint density, contextual noise, perspective/persona juggling, ambiguity resolution

> **Related reading:** *On the Importance of Task Complexity in Evaluating LLM-Based Multi-Agent Systems* (Tang et al.) defines depth as the length of the reasoning chain and width as the breadth of skills needed at each step. They found single-agent models lose logical consistency as depth grows.

## Original Plan

Original plan was to make a scorer for the model that scores the model based on keywords that show up in HuggingFace Scraper that likely correspond to an aspect of this estimation matrix (width x depth)

Scratched most of the first plan because the model scorer was too subjective. The scorer would have hard cutoffs at certain parameter counts, even though nothing backed them up.

> **Related reading:** AutoMix ranks models by parameter count, but the Chinchilla paper shows more parameters doesn't always mean more accuracy; the tokens-per-parameter ratio matters. That's why hard parameter cutoffs were a weak basis for scoring.

## Looking for a Benchmarking API

We then thought of leveraging an LLM benchmarking API which would allow us to query benchmark results of different models to rank them on intelligence. We looked across the internet but couldn't find a platform that provided extensive benchmark results for open-weight models. For example, companies such as LiquidAI and some other smaller companies.

Then after doing some extensive research on the internet, we found a company that provides a chat interface for users to query a variety of different LLMS in one space. They also provide model ranking based off different criteria such as cost per session, market share, tool calls, etc.

> **Related reading:** LiveBench warns that benchmarks which stay online for years can leak into newer models' training data, inflating their scores. Third-party intelligence scores should be treated with that in mind.

## Training a BERT Classifier

Taking inspiration from the readings, we felt that the most consistent solution was to train a BERT model on prompt classification to determine if the task at hand should be handed to a more intelligent model or to a smaller, more cost-effective model.

Since there are a variety of different use cases for LLMs, we thought it would be appropriate to determine what kind of task is at hand. For example: coding, writing, logic, etc. We found a dataset on HuggingFace with LLM prompts with corresponding prompt categories and labels indicating whether they were simple or complex. We used this dataset to train a multihead BERT text classification model. We decided to use DistilBERT because it has 1/3 of the parameters of BERT, but pretty much the same intelligence since it is distilled; therefore it would be even cheaper and faster at inference.

> **Related reading:** HybridLLM trained a ~300M-parameter BERT router and found its overhead negligible. RouteLLM also tested a BERT win-rate classifier, though matrix factorization performed best there, which is worth comparing against.

## Mapping Categories to Benchmarks

Now that we trained the model, we have to map it to the model benchmarks. At this stage of the prototype, we wrote a script to retrieve model usage cost, intelligence score, as well as a programming score.

For now we set the ratios for coding: intelligence based on different prompt categories.

- **Coding:** 3: 1
- **Data manipulation:** 1: 1
- **Problem solving:** 1: 4
- **Logical Reasoning:** 1: 5
- **Other:** 0: 1

> **Related reading:** LLMRouterBench found that different models really are better at different questions, which supports weighting benchmarks by prompt category.

If the prompt is mapped to logic, then we use the HuggingFace scraper from earlier to make sure it is mapped to a model that is a reasing/Chain of Thought model.

> **Related reading:** X-Router treats "does this task need extra reasoning?" as its own decision, separate from other routing choices, which matches flagging reasoning models only for logic prompts.

Based off whether the prompt is simple or complex, if it's complex, the program will select the model with the highest intellgince/coding scores. (in line with the ratios). If it is simple, then it picks the most cost-effective model that reaches 80% of the "best" model's intelligence/coding score.

> **Related reading:** RouteLLM uses a threshold α on the probability that the strong model wins, and HybridLLM relaxes its label to "small is within *t* of large". Both are the same idea as the 80% cutoff. AutoMix frames the trade-off formally as R = P − λC, where λ sets how much cost matters.

## Pipeline Diagram

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400, "curve": "linear"}, "themeVariables": {"edgeLabelBackground": "#ffffff"}}}%%
flowchart LR
    OR["OpenRouter<br/>snapshot"]
    HF["Hugging Face<br/>model cards"]
    UP["User<br/>prompt <i>x</i>"]

    IDX["Intelligence &amp; coding<br/>indexes (min–max scaled)"]
    PRICE["Blended price<br/>0.75 <i>p</i><sub>in</sub> + 0.25 <i>p</i><sub>out</sub>"]
    REASON["Reasoning flag ⇒ +β<br/><i>other card fields unused</i>"]
    BERT["DistilBERT encoder<br/>with two heads"]

    RANK["Rank pool 𝓜<br/>by <i>S</i><sub>c</sub>(<i>m</i>)<br/><br/><i>skip unpriced<br/>or unscored</i>"]
    SPLIT((" "))

    COMPLEX["<b>COMPLEX:</b><br/>highest <i>S</i><sub>c</sub>"]
    SIMPLE["<b>SIMPLE:</b> cheapest<br/>with <i>S</i><sub>c</sub> ≥ τ max <i>S</i><sub>c</sub>"]
    MODEL["Model<br/><i>m</i>*"]

    OR --> IDX
    OR --> PRICE
    HF --> REASON
    UP --> BERT

    IDX --> RANK
    PRICE --> RANK
    REASON --> RANK
    BERT -- "category <i>c</i>(<i>x</i>)" --> RANK

    RANK --- SPLIT
    BERT -- "complexity <i>k</i>(<i>x</i>)" --> SPLIT
    SPLIT --> COMPLEX
    SPLIT --> SIMPLE

    COMPLEX --> MODEL
    SIMPLE --> MODEL

    classDef box fill:#e8eef7,stroke:#2f4f7f,color:#000
    classDef input fill:#ffffff,stroke:#2f4f7f,color:#000
    classDef junction fill:#ffffff,stroke:#2f4f7f
    class IDX,PRICE,REASON,BERT,RANK,COMPLEX,SIMPLE,MODEL box
    class OR,HF,UP input
    class SPLIT junction
```

## Placeholders and Further Research

These ratios and thresholds are just placeholders for now. This is the area of further research opportunity, to find how we can more effectively use these model benchmark results with the given category from the BERT model. The 80% threshold is also just a placeholder and is an area we can test to find the optimal threshold of how much of the most intelligent model available the smaller model has to achieve for it to be effective.

> **Related reading:**
> - **Tuning the 80% threshold:** sweep it the way RouteLLM sweeps α and report APGR and CPT, turning the placeholder into a measurable cost-vs-quality curve.
> - **Tuning the ratios:** following LLMRouterBench, build an Oracle (the cheapest model that answered each question correctly) and compare against simple baselines: always cheapest, always strongest, random, and simple rules.
> - **Alternative router:** the few-shot/kNN router from *Generalising LLM Routing Using Past Performance Retrieval* is a strong baseline, and it can add new models without retraining, which matters as the OpenRouter snapshot changes.

End objective is to apply this router to sports analytics applications.


