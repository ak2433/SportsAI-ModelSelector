## Research question

Given a task, which open-weight model is optimal once quality and cost are both counted? Optimal means optimal under a budget (smallest model that still fits, and the quality–cost Pareto set), not the single largest checkpoint.

## Timeline 

- Learn overview of different kinds of models and their capabilities
    - Parameters and active parameters
    - Context length
    - Tool calling and modalities
    - Model length vs width
- Create a HuggingFace scraper for model information
- Learn about routing between a strong and weak model
- Research if ways exist to expand routing to more than two models
- Leveraging model benchmarks?


## Papers

Routing and cost:

- Hu et al., [RouterBench](https://arxiv.org/abs/2403.12031)
- Ong et al., [RouteLLM](https://arxiv.org/abs/2406.18665)
- Chen, Zaharia, and Zou, [FrugalGPT](https://arxiv.org/abs/2305.05176)
- Aggarwal et al., [AutoMix](https://arxiv.org/abs/2310.12963)
- Ding et al., [Hybrid LLM](https://arxiv.org/abs/2404.14618)
- Jiang et al., [LLM-Blender](https://arxiv.org/abs/2306.02561) (answer ranking after generation; skip while the tool is metadata-only)
- [AdaptiveLLM](https://arxiv.org/abs/2506.10525) (chain-of-thought length as difficulty, then a cheap classifier)
- [arXiv:2312.11511](https://arxiv.org/abs/2312.11511) (complexity class mapped onto model tiers; the authors say the mapping still needs work)

Model measurement:

- Liang et al., [HELM](https://arxiv.org/abs/2211.09110)
- Ye et al., [FLASK](https://arxiv.org/abs/2307.10928)
- Chiang et al., [Chatbot Arena](https://arxiv.org/abs/2403.04132)
- Hoffmann et al., [Chinchilla](https://arxiv.org/abs/2203.15556)
- Hsieh et al., [Distilling Step-by-Step](https://arxiv.org/abs/2305.02301)
- [Open LLM Leaderboard](https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard) and [Artificial Analysis](https://artificialanalysis.ai/) for skill and speed numbers

Task measurement:

- Wood, *Organizational Behavior and Human Decision Processes*, 1986, [doi:10.1016/0749-5978(86)90044-0](https://doi.org/10.1016/0749-5978(86)90044-0)
- Campbell, *Academy of Management Review*, 1988, [doi:10.5465/amr.1988.4306985](https://doi.org/10.5465/amr.1988.4306985)
- Yao et al., [Tree of Thoughts](https://arxiv.org/abs/2305.10601)
- Tang et al., [arXiv:2510.04311](https://arxiv.org/abs/2510.04311)
- Shojaee et al., [Illusion of Thinking](https://arxiv.org/abs/2506.06941)
- [“Which LLM should I use?”](https://arxiv.org/abs/2402.01687) is a student user study. Use it later as a human-agreement evaluation, not as a scoring function.


## SportsAI data and evaluation release

The [research release](docs/research/README.md) covers source validation,
benchmark generation, local model inference, deterministic scoring and
reproduction. The [results report](docs/research/RESULTS.md) summarizes the
120-question Qwen2.5 3B run.

Phase 2 independently verifies the fixed benchmark and compares Qwen2.5 3B
with Phi-3.5 Mini. [v1.1 comparison report](docs/research/RESULTS_V1_1.md).

[December 8 meeting packet](docs/research/DECEMBER_8_RESEARCH_MEETING.md) ·
[Verified prototype integration status](docs/research/TEAM_INTEGRATION_AND_CODE_AUDIT.md)
