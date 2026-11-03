# Open-Jev cosine router experiment

RouteLLM-style gate: embed the query, compare to an Open-Jev question bank, then

- **`max_cos ≥ τ`** → [Open-Jev-2B](https://huggingface.co/ZefanCai/Open-Jev-2B) (`jev.server` in Docker)
- **`max_cos < τ`** → `mistral:7b-instruct-q4_K_M` via **Ollama** (Docker, CPU by default)

Models are **not** started by the Python scripts. Use Docker when you are ready to run.

## Prerequisites

- Docker Desktop with **NVIDIA Container Toolkit** (for Open-Jev on the 1080 Ti)
- Host Python 3.10+ for embeddings / router (`pip install -r requirements.txt`)
- ~12 GB disk for the first Open-Jev image build

## 1. Configure

```bash
cd Expiraments
copy .env.example .env   # Windows
# edit .env if needed — JEV_BATCH_SIZE=8 suits an 11GB 1080 Ti
```

## 2. Start model servers (when ready — do not do this until you intend to run)

```bash
docker compose up -d --build
docker compose ps                    # wait until open-jev is (healthy)
docker compose exec ollama ollama pull mistral:7b-instruct-q4_K_M
curl http://127.0.0.1:8791/health
curl http://127.0.0.1:11434/api/tags
```

Notes:

- First `open-jev` build downloads ~4.6 GB of weights into the image (pinned from the [Open-Jev](https://github.com/Zefan-Cai/Open-Jev) Dockerfile).
- Default Torch index is **cu126** (better for Pascal than upstream cu128). Override with `TORCH_INDEX_URL` in `.env`.
- **Mistral stays on CPU** so it does not fight Open-Jev for the 1080 Ti. Optional GPU Mistral: stop `open-jev`, then `docker compose --profile gpu-mistral up -d ollama-gpu`.
- No GPU toolkit: `docker compose --profile cpu up -d --build open-jev-cpu ollama` (slow).

Stop:

```bash
docker compose down
```

## 3. Prepare data + embeddings (host; no model servers required)

```bash
pip install -r requirements.txt
python export_openjev_questions.py   # already done if openjev_questions.csv exists
python export_eval_set.py            # eval_holdout.jsonl + eval_ood_sports.jsonl
python build_embeddings.py           # openjev_embeddings.npy via MiniLM on CPU
```

## 4. Router (gate only vs live calls)

Gate only (safe smoke test of embeddings):

```bash
python decision.py --query "Should we refund this ticket?" --tau 0.35
python decision.py --eval-file eval_holdout.jsonl --dry-run --limit 20
python sweep_tau.py                  # writes runs/tau_sweep.csv (call rates only)
```

Live calls (Docker must be healthy):

```bash
python decision.py --eval-file eval_holdout.jsonl --call --limit 20
python sweep_tau.py --call --limit 30
```

Logs append to `runs/router_log.jsonl`.

## Layout

| Path | Role |
| --- | --- |
| `docker-compose.yml` | Open-Jev-2B + Ollama |
| `helpers.py` | Bank embeddings, `max_cosine`, `S(q,q')` |
| `clients.py` | HTTP to Jev `/v1/systemone` and Ollama chat |
| `decision.py` | τ gate + optional model calls |
| `build_embeddings.py` | MiniLM → `openjev_embeddings.npy` |
| `export_eval_set.py` | Held-out labels + OOD sports |
| `sweep_tau.py` | τ grid, Jev-call rates, optional PGR |

## Hardware note (1080 Ti + 64 GB RAM)

Open-Jev-2B peaks around ~7 GB VRAM in published smokes; keep `JEV_BATCH_SIZE=8`. Official Open-Jev is a LoRA + decision head (not a GGUF chat model)—Docker is the supported local path. Mistral Q4 on CPU is fine with 64 GB RAM for this experiment size.
