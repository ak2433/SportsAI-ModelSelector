#!/usr/bin/env python3
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = Path(__file__).with_name("sports_source_registry.json")
data = json.loads(REGISTRY.read_text())

# One folder per sport, with provider/competition handled by scripts/metadata inside.
sports = sorted({row["sport"] for row in data["sports"]})
for sport in sports:
    base = ROOT / "datasets" / sport
    (base / "raw").mkdir(parents=True, exist_ok=True)
    (base / "processed").mkdir(parents=True, exist_ok=True)

gitignore = ROOT / ".gitignore"
text = gitignore.read_text() if gitignore.exists() else ""
marker = "# Master sports data lake"
lines = [marker]
for sport in sports:
    lines.append(f"datasets/{sport}/raw/")
    lines.append(f"datasets/{sport}/processed/")
block = "\n".join(lines) + "\n"

if marker not in text:
    with gitignore.open("a", encoding="utf-8") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        f.write("\n" + block)

print(f"Created/verified {len(sports)} sport folders.")
print("Raw/processed directories are ignored by Git.")
print("Registry:", REGISTRY)
