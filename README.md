# Prompt Router

How the router works is in [writeup.md](writeup.md). Formal research paper format made with [Paper Orchestra](https://github.com/google-research/paper-orchestra): [research paper (PDF)](research-writeup/papers/nway-routing/latex/main.pdf).

## Run it

From `Router-Tool/`:

```shell
python -m pip install -r router/requirements.txt
python benchmark-fetcher/fetch.py --metadata-only
python router/train_distilbert.py
python router/route.py --text "Write a SQL query for each team's home record."
```

`--metadata-only` keeps the bundled OpenRouter snapshot and refreshes the Hugging Face model cards. Training writes `router/outputs/distilbert-multitask` and downloads the base model if it is not already cached.

To print the labels without ranking models:

```shell
python router/predict.py --text "..."
```

Pass one label to override that prediction, or both to skip the classifier:

```shell
python router/route.py --text "..." --category Coding --type Simple
```

`route.py` prints the labels and their confidence, the weights used, candidate scores and blended prices in USD per million tokens, and a final `route to <model>` line. Add `--send` to send the prompt to the selected model and print its response, elapsed time, and reported cost. Only `--send` needs `OPENROUTER_API_KEY` in the environment or in `benchmark-fetcher/.env`.

To route against a fresh OpenRouter snapshot instead of the bundled file:

```shell
python benchmark-fetcher/fetch.py --models benchmark-fetcher/models-live.json
python router/route.py --models benchmark-fetcher/models-live.json --text "..."
```

Use `--skip-hugging-face` to refresh only OpenRouter data.

The bundled `models.json` was fetched on December 21, 2026. `models-2026-11-16.json` is the earlier snapshot, kept because the saved v1.2 sports router selection records its hash. It has no `coding_agent_index`, so the current router ranks it on intelligence only.

If category weights would drop more than 20% of the candidates that have an intelligence score, the router prints a warning and ranks every candidate on intelligence only.
