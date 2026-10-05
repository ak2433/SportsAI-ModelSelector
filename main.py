"""CLI for the open-model catalog.

refresh fetches and stores the metadata prior. recommend runs the
interactive questionnaire and prints a JSON pick. Non-interactive
profiles, list/show, and skill-vector ranking are not implemented; see
.cursor/plans/optimal_open_llm_cli.plan.md.
"""

from __future__ import annotations

import argparse
import json
import sys

from catalog.fetch import list_catalog_documents
from catalog.match import match_models
from catalog.score import score_document
from catalog.store import init_db, list_models, upsert_model
from task.survey import ask_task_profile


def cmd_refresh(limit: int) -> int:
    conn = init_db()
    upserted = 0
    skipped = 0

    for doc in list_catalog_documents(limit=limit):
        model_id = doc.get("model")
        if not model_id:
            skipped += 1
            print("skip: document has no model id", file=sys.stderr)
            continue
        try:
            upsert_model(conn, score_document(doc))
            upserted += 1
            print(f"upserted {model_id}")
        except Exception as exc:
            skipped += 1
            print(f"skip {model_id}: {exc}", file=sys.stderr)

    conn.close()
    print(f"refresh done: {upserted} upserted, {skipped} skipped")
    return 0 if upserted else 1


def cmd_recommend(task_text: str | None) -> int:
    if task_text:
        print(
            "Text-based task profiling is not implemented yet.\n"
            "Run without --task for the interactive questionnaire:\n"
            "  python main.py recommend",
            file=sys.stderr,
        )
        return 1

    conn = init_db()
    catalog = list_models(conn)
    conn.close()

    if not catalog:
        print(
            "Catalog is empty. Fetch and score models first:\n"
            "  python main.py refresh --limit 30",
            file=sys.stderr,
        )
        return 1

    profile = ask_task_profile()
    result = match_models(catalog, profile)
    print("\n" + json.dumps(result, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="SportsAI model catalog")
    sub = parser.add_subparsers(dest="command", required=True)

    refresh = sub.add_parser("refresh", help="Fetch Hub models, score, and upsert into SQLite")
    refresh.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of top downloaded models to fetch (default: 5)",
    )
    refresh.set_defaults(handler=lambda args: cmd_refresh(args.limit))

    recommend = sub.add_parser(
        "recommend",
        help="Pick models for a task (interactive questionnaire; --task NLP later)",
    )
    recommend.add_argument(
        "--task",
        default=None,
        help="Free-text task description (not implemented yet)",
    )
    recommend.set_defaults(handler=lambda args: cmd_recommend(args.task))

    args = parser.parse_args()
    sys.exit(args.handler(args))


if __name__ == "__main__":
    main()
