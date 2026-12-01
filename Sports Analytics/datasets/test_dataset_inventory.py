"""Fixture checks for archive inventory without external data or downloads."""

import json
from pathlib import Path
import tempfile
import unittest

from dataset_inventory import archive_tree, inventory


class MetadataInventoryTests(unittest.TestCase):
    def test_coverage_and_duplicate_signals_do_not_modify_assets(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            payload = b"id,score\n5,2\n"
            items = []
            for tag, name in (("nba_box", "games_2024.csv"), ("nba_box_copy", "games_2024.csv"),
                              ("nba_schedules", "games_2025.csv")):
                items.append({"sport": "basketball", "tag": tag, "name": name, "size": len(payload)})
                if "2025" in name:
                    continue
                path = root / "basketball/raw/sportsdataverse" / tag / name
                path.parent.mkdir(parents=True)
                path.write_bytes(payload)
            manifest = root / "acquisition_state/sportsdataverse_selected_assets.json"
            manifest.parent.mkdir()
            manifest.write_text(json.dumps(items))
            out = root / "data.jsonl"
            summary = inventory(root, out)
            rows = [json.loads(line) for line in out.read_text().splitlines()]
            self.assertEqual(summary["verification"]["size_match"], 2)
            self.assertEqual(summary["verification"]["missing"], 1)
            self.assertEqual(summary["sampled_duplicate_hash_groups"], 1)
            self.assertEqual(summary["sampled_duplicate_hash_assets"], 2)
            self.assertEqual(rows[0]["filename_year_hints"], ["2024"])
            self.assertEqual(rows[0]["sample_metadata"]["columns"], ["id", "score"])
            self.assertEqual(archive_tree(root)["catalog"]["basketball"]["raw_files"], 2)

    def test_inventory_prefers_new_versioned_manifest_over_original(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state = root / "acquisition_state"
            state.mkdir()
            original = state / "sportsdataverse_selected_assets.json"
            original.write_text("[]")
            row = {"sport": "baseball", "tag": "test", "name": "game.csv", "size": 12}
            (state / "sportsdataverse_selected_assets_v2.json").write_text(json.dumps([row]))
            self.assertEqual(inventory(root, root / "data.jsonl")["verification"]["missing"], 1)
            self.assertEqual(original.read_text(), "[]")
