# SportsAI research release checkpoint

- Objective — data validation, fixed sports benchmark, deterministic evaluation, local experiments and handoff. Router and catalog are outside scope.
- Source checkout — `/Users/oles_spodin/Desktop/SportsAI-ModelSelector-team`. Release work uses a separate clone under this Codex chat's `work/SportsAI`. Feature branch `oles-data-evaluation-final-2026`.
- Starting base — remote `main` at `22c124b85e31f53c526ebf99a0fc2be1e2484fba`. Run `git log -1 --oneline` for the current checkpoint commit.
- Verified — GitHub viewer has WRITE, feature branch name was free, four local core Parquet datasets exist, Anaconda Python 3.12 has DuckDB and Matplotlib, and Ollama lists Qwen2.5 3B.
- Data discovery — original checkout's `datasets` directory. Keep processing local. The release code will accept that path explicitly.
- Acquisition — original checkout has untracked acquisition code and outputs. Process listing was sandbox-blocked. Preserve all acquisition activity and files. No downloads were started.
- Tests and generated outputs — discovery SQL and runtime listing executed. Formal tests and model evaluation pending.
- Next action — from this clone, implement and verify the Retrosheet data-to-score slice with the installed model before expanding.

## Retrosheet vertical slice

The baseball-only pilot generated four questions from Retrosheet and used Ollama
Qwen2.5 3B to answer all four. The evaluator scored 3/4 and the report command
produced tables and PNGs in the clone's ignored
`Sports Analytics/benchmarks/results/research-pilot/`. This was a pipeline check.
Earlier tests passed: 7 historical benchmark unittest cases and 8 statistics
pytest cases. Next, add the other three source queries and run the fixed
30-per-sport benchmark.
