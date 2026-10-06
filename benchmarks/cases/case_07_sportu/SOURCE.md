# SPORTU source

Paper: **SPORTU: A Comprehensive Sports Understanding Benchmark for Multimodal Large Language Models** (ICLR 2025)

Official repository: https://github.com/chili-lab/SPORTU

Reference paper: https://openreview.net/forum?id=x1yOHtFfDh

The official repository provides:

- `data/SportU_text.json`
- `data/SportU_Video_mc.json`
- `data/SportU_video_oe.json`
- a Google Drive folder for the video media

The paper reports **1,701 slow-motion clips** and **12,048 video QA pairs**, comprising **10,973 multiple-choice** and **1,075 open-ended** questions. Verification of the official JSON confirms that the 10,973 MC rows intentionally reuse **1,701 unique video IDs**, because a video can have several questions; **1,867** of those MC rows are hard. This project creates a stable unique QA ID for each row and keeps the original video ID as `media_id`. It uses the **hard multiple-choice video subset** by default because it directly tests video perception plus rule/foul/technical-error reasoning while retaining deterministic scoring.

## Data policy

The integration does not vendor SPORTU annotations or media. The public repository did not contain an explicit top-level license file when this integration was verified, and the videos originate from multiple upstream sources. `benchmarks/scripts/fetch_external_data.py` therefore clones the authors' annotation repository locally, records the exact Git commit SHA, and optionally downloads the authors' Google Drive media to a Git-ignored directory.

Raw annotations contain answers. Model-visible query files are generated under `benchmarks/runtime_data/` with the answer field removed. The evaluator reads the original labels only after model inference.
