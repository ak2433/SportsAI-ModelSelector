# Inference hardware and latency provenance

The inference log and prediction times locate all three 120-request blocks
on the local Ollama service. Contemporary logs identify an Apple M5 Metal
device and 16 GiB system memory. They show Qwen and Phi layers being
offloaded. The current host inventory supplies the detailed machine and OS
identification. The run bundles themselves lack a hardware and OS snapshot.

| Item | Evidence and verified scope |
| --- | --- |
| Machine | Current `system_profiler` reports MacBook Pro, `Mac17,2`, Apple M5, 10-core CPU (4 performance and 6 efficiency), 10-core Apple M5 GPU, Metal supported, and 16 GB memory. Historical Ollama logs corroborate M5, 16 GiB and Metal. Chassis identifier and OS build were not independently saved in the run records. |
| Operating system | Current inventory reports macOS 26.6.2 (25G83). Historical run bundles and inspected runner traces do not pin the OS build. |
| Execution | Ollama 0.40.16, local loopback `127.0.0.1:11434`, native `llama-server`. Three saved timing windows match 120 POSTs each. Qwen logged 37/37 layers offloaded, and Phi 33/33. Metal model buffers and some CPU-side buffers appear in the log. |
| Qwen checkpoint | `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`. The installed tag resolves to that digest and reports Q4_K_M, 3.1B. |
| Phi checkpoint | `phi3.5:3.8b`, digest `61819fb370a3c1a9be6694869331e5f85f867a079e9271d66cb223acb81d04ba`. The installed matching tag reports Q4_0, 3.8B. |
| Protocol | Temperature 0, seed 4900, context 2,048, maximum 32 output tokens, 90-second timeout, no tools. Non-streaming requests ran sequentially from one Python worker per run. The models ran separately in v1.1. Keepalive was two minutes. |
| Measurement | The same client `perf_counter` timing surrounds each complete HTTP request and JSON read. Aggregate p50 and p95 use nearest rank. Token counts come from Ollama `prompt_eval_count` and `eval_count` and use model-specific tokenizers. `load_duration` is Ollama telemetry. |

| Run | Local request window (ET) | First client request | First Ollama load | p50 / p95 | Input / output tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen v1.0 | November 30, 23:37 | 76 ms | 9.2 ms | 185 / 238 ms | 16,375 / 315 |
| Phi v1.1 | December 1, 00:04–00:05 | 3,286 ms | 2,791.4 ms | 245 / 577 ms | 18,050 / 414 |
| Qwen v1.1 | December 1, 00:07 | 1,679 ms | 1,560.3 ms | 171 / 217 ms | 16,375 / 315 |

The two Qwen latency distributions come from **separate inference runs**
using the same benchmark, checkpoint, settings, and measurement method. The
120 raw answers match. The v1.0 run followed an earlier pilot while Qwen was
already loaded, whereas the v1.1 run started a fresh Qwen runner after Phi
expired. Startup explains the large difference in first requests. The
evidence does not isolate why the later Qwen run had lower p50 and p95.
Replay reproduces scores and the aggregation of recorded measurements.
Fresh inference can produce different timings under a different machine,
load, cache, OS or runtime.

Evidence checked consisted of the original prediction bundles, timed
`/api/generate` entries and runner offload lines in Ollama's local server
log, the pinned runner source, `ollama show`, and a `system_profiler`
inventory with identifiers such as serial numbers omitted. Full local
server logs and private paths are not distributed. [Matched comparison](RESULTS_V1_1.md).
