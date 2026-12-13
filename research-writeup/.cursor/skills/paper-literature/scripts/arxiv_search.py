#!/usr/bin/env python3
"""Search the arXiv API and save citation records.

Citations for the paper-literature skill must come from this script.
The script never invents papers: every saved record is parsed from an
Atom response from export.arxiv.org.

Examples:
  python arxiv_search.py search --query "long-context video generation" \\
      --cutoff 2024-11 --max-results 8 \\
      --out papers/demo/literature/candidates/001.json

  python arxiv_search.py accept --src papers/demo/literature/candidates/001.json \\
      --ids ARXIV_ID --merge papers/demo/literature/citation_map.json \\
      --bib papers/demo/literature/references.bib

  python arxiv_search.py title --title "Exact Title From The Notes" \\
      --cutoff 2024-11 --merge papers/demo/literature/citation_map.json \\
      --bib papers/demo/literature/references.bib

  python arxiv_search.py self-check
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

API_URL = "https://export.arxiv.org/api/query"
USER_AGENT = "paper-orchestra-cursor/arxiv_search (local research writing)"
MIN_INTERVAL_SECONDS = 3.0
TITLE_MATCH_THRESHOLD = 0.9
ABSTRACT_LIMIT = 1500
ATOM = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"
STOPWORDS = {
    "the",
    "a",
    "an",
    "in",
    "on",
    "at",
    "for",
    "to",
    "of",
    "and",
    "is",
    "are",
    "with",
    "by",
    "study",
}


def cutoff_deadline(cutoff: str) -> datetime:
    """Return the exclusive upper bound for a YYYY-MM or YYYY-MM-DD cutoff.

    A paper is kept only when its arXiv announcement time is strictly before
    this instant. YYYY-MM means before the first day of that month.
    """
    parts = [int(piece) for piece in cutoff.split("-")]
    if len(parts) == 2:
        year, month = parts
        day = 1
    elif len(parts) == 3:
        year, month, day = parts
    else:
        raise ValueError(f"Cutoff must be YYYY-MM or YYYY-MM-DD, got {cutoff!r}")
    return datetime(year, month, day, tzinfo=timezone.utc)


def parse_arxiv_time(value: str) -> datetime:
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def is_before_cutoff(published: str, cutoff: str) -> bool:
    return parse_arxiv_time(published) < cutoff_deadline(cutoff)


def normalize_title(title: str) -> str:
    collapsed = re.sub(r"\s+", " ", title).strip().lower()
    return re.sub(r"[^a-z0-9 ]", "", collapsed)


def title_ratio(left: str, right: str) -> float:
    return SequenceMatcher(None, normalize_title(left), normalize_title(right)).ratio()


def arxiv_id_from_url(url: str) -> str:
    match = re.search(r"arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})", url, re.I)
    if not match:
        raise ValueError(f"No arXiv id in {url}")
    return re.sub(r"v\d+$", "", match.group(1))


def citation_key(authors: list[str], year: int, title: str) -> str:
    if authors:
        last = re.sub(r"[^A-Za-z]", "", authors[0].split()[-1]).capitalize() or "Unknown"
    else:
        last = "Unknown"
    words = re.sub(r"[^a-z0-9\s]", "", title.lower()).split()
    meaningful = [word.capitalize() for word in words if word not in STOPWORDS]
    title_part = "".join(meaningful[:2]) if meaningful else "Paper"
    return f"{last}{year}{title_part}"


def unique_key(base: str, used: set[str]) -> str:
    if base not in used:
        return base
    suffix = "a"
    while f"{base}{suffix}" in used:
        suffix = chr(ord(suffix) + 1)
    return f"{base}{suffix}"


def bibtex_escape(value: str) -> str:
    return (
        value.replace("\\", r"\textbackslash{}")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("#", r"\#")
        .replace("_", r"\_")
        .replace("\n", " ")
        .strip()
    )


def render_bibtex(paper: dict) -> str:
    authors = " and ".join(bibtex_escape(name) for name in paper["authors"]) or "Unknown"
    lines = [
        f"@misc{{{paper['citation_key']},",
        f"  title = {{{bibtex_escape(paper['title'])}}},",
        f"  author = {{{authors}}},",
        f"  year = {{{paper['year']}}},",
        f"  eprint = {{{paper['arxiv_id']}}},",
        "  archivePrefix = {arXiv},",
    ]
    if paper.get("primary_category"):
        lines.append(f"  primaryClass = {{{paper['primary_category']}}},")
    if paper.get("doi"):
        lines.append(f"  doi = {{{bibtex_escape(paper['doi'])}}},")
    if paper.get("journal_ref"):
        lines.append(f"  journal = {{{bibtex_escape(paper['journal_ref'])}}},")
    lines.append(f"  url = {{{paper['url']}}}")
    lines.append("}")
    return "\n".join(lines)


def _text(entry: ET.Element, tag: str) -> str:
    node = entry.find(f"{{{ATOM}}}{tag}")
    if node is None or node.text is None:
        return ""
    return re.sub(r"\s+", " ", node.text).strip()


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    papers = []
    for entry in root.findall(f"{{{ATOM}}}entry"):
        title = _text(entry, "title")
        if not title or title == "Error":
            continue
        authors = []
        for author in entry.findall(f"{{{ATOM}}}author"):
            name = author.find(f"{{{ATOM}}}name")
            if name is not None and name.text:
                authors.append(re.sub(r"\s+", " ", name.text).strip())
        published = _text(entry, "published")
        abstract = _text(entry, "summary")
        if len(abstract) > ABSTRACT_LIMIT:
            abstract = abstract[:ABSTRACT_LIMIT].rstrip() + "... [Truncated]"
        entry_id = _text(entry, "id")
        arxiv_id = arxiv_id_from_url(entry_id)
        category = entry.find(f"{{{ARXIV_NS}}}primary_category")
        primary = category.get("term", "") if category is not None else ""
        doi_node = entry.find(f"{{{ARXIV_NS}}}doi")
        journal_node = entry.find(f"{{{ARXIV_NS}}}journal_ref")
        pdf_url = ""
        for link in entry.findall(f"{{{ATOM}}}link"):
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf_url = link.get("href", "")
                break
        year = parse_arxiv_time(published).year if published else 0
        papers.append(
            {
                "title": title,
                "authors": authors,
                "year": year,
                "published": published,
                "abstract": abstract,
                "arxiv_id": arxiv_id,
                "primary_category": primary,
                "doi": doi_node.text.strip() if doi_node is not None and doi_node.text else "",
                "journal_ref": (
                    re.sub(r"\s+", " ", journal_node.text).strip()
                    if journal_node is not None and journal_node.text
                    else ""
                ),
                "url": f"https://arxiv.org/abs/{arxiv_id}",
                "pdf_url": pdf_url,
            }
        )
    return papers


def _rate_limit_path() -> Path:
    path = Path.home() / ".cache" / "paper-orchestra" / "arxiv_last_request"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def wait_for_rate_limit() -> None:
    stamp_path = _rate_limit_path()
    if stamp_path.exists():
        try:
            last = float(stamp_path.read_text().strip())
        except ValueError:
            last = 0.0
        remaining = MIN_INTERVAL_SECONDS - (time.time() - last)
        if remaining > 0:
            time.sleep(remaining)
    stamp_path.write_text(str(time.time()))


def fetch_query(params: dict[str, str]) -> bytes:
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    wait_for_rate_limit()
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code != 429:
            raise
        time.sleep(MIN_INTERVAL_SECONDS)
        wait_for_rate_limit()
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()


def keep_paper(paper: dict, cutoff: str) -> str | None:
    if not paper.get("abstract"):
        return "missing abstract"
    if not paper.get("published"):
        return "missing published date"
    if not is_before_cutoff(paper["published"], cutoff):
        return f"published {paper['published']} is not before {cutoff}"
    return None


def select_title_match(candidates: list[dict], title: str) -> tuple[dict | None, list[dict]]:
    ranked = sorted(candidates, key=lambda paper: title_ratio(title, paper["title"]), reverse=True)
    rejected = []
    best = None
    for paper in ranked:
        ratio = round(title_ratio(title, paper["title"]), 3)
        if best is None and ratio >= TITLE_MATCH_THRESHOLD:
            best = paper
            continue
        rejected.append({"title": paper["title"], "arxiv_id": paper["arxiv_id"], "reason": f"title ratio {ratio}"})
    if best is None and ranked:
        top = ranked[0]
        ratio = round(title_ratio(title, top["title"]), 3)
        rejected.append(
            {
                "title": top["title"],
                "arxiv_id": top["arxiv_id"],
                "reason": f"best title ratio {ratio} is below {TITLE_MATCH_THRESHOLD}",
            }
        )
    return best, rejected


def attach_provenance(paper: dict, section: str, reason: str, used_keys: set[str]) -> dict:
    key = unique_key(citation_key(paper["authors"], paper["year"], paper["title"]), used_keys)
    used_keys.add(key)
    stored = dict(paper)
    stored["citation_key"] = key
    stored["found_in_section"] = section
    stored["reason"] = reason
    stored["bibtex"] = render_bibtex(stored)
    return stored


def load_map(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a citation map object")
    return data


def merge_papers(path: Path, papers: list[dict]) -> tuple[list[dict], list[str]]:
    existing = load_map(path)
    known_ids = {item.get("arxiv_id"): key for key, item in existing.items()}
    used = set(existing)
    added = []
    already = []
    for paper in papers:
        prior = known_ids.get(paper["arxiv_id"])
        if prior:
            already.append(prior)
            continue
        stored = attach_provenance(
            paper,
            paper.get("found_in_section", ""),
            paper.get("reason", ""),
            used,
        )
        existing[stored["citation_key"]] = stored
        known_ids[stored["arxiv_id"]] = stored["citation_key"]
        added.append(stored)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return added, already


def append_bib(path: Path, papers: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    blocks = []
    for paper in papers:
        key = paper["citation_key"]
        if re.search(rf"@\w+\{{{re.escape(key)},", current):
            continue
        blocks.append(paper["bibtex"])
    if not blocks:
        return
    prefix = "" if current.endswith("\n") or not current else "\n"
    separator = "\n\n" if current.strip() else ""
    path.write_text(current + prefix + separator + "\n\n".join(blocks) + "\n", encoding="utf-8")


def prepare_hits(papers: list[dict], cutoff: str, section: str, reason: str) -> tuple[list[dict], list[dict]]:
    kept = []
    rejected = []
    for paper in papers:
        reason_rejected = keep_paper(paper, cutoff)
        if reason_rejected:
            rejected.append({"title": paper.get("title", ""), "arxiv_id": paper.get("arxiv_id", ""), "reason": reason_rejected})
            continue
        paper["found_in_section"] = section
        paper["reason"] = reason
        kept.append(paper)
    return kept, rejected


def emit(payload: dict, merge: str | None, bib: str | None) -> None:
    papers = payload["papers"]
    if merge:
        added, already = merge_papers(Path(merge), papers)
        payload["added_keys"] = [paper["citation_key"] for paper in added]
        payload["existing_keys"] = already
        payload["papers"] = added
        if bib:
            append_bib(Path(bib), added)
    elif bib:
        stamped = []
        used: set[str] = set()
        for paper in papers:
            stamped.append(
                attach_provenance(paper, paper.get("found_in_section", ""), paper.get("reason", ""), used)
            )
        payload["papers"] = stamped
        append_bib(Path(bib), stamped)
    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")


def write_payload(payload: dict, out_path: str | None) -> None:
    if not out_path:
        return
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def command_search(args: argparse.Namespace) -> None:
    query = args.query
    if ":" not in query.split()[0]:
        query = f'all:"{args.query}"'
    if args.merge or args.bib:
        raise ValueError("search only lists candidates; run accept --ids to write the citation map")
    raw = fetch_query({"search_query": query, "start": "0", "max_results": str(args.max_results * 3)})
    fetched = parse_feed(raw)[: args.max_results * 3]
    kept, rejected = prepare_hits(fetched, args.cutoff, args.section, args.reason or args.query)
    payload = {
        "mode": "search",
        "query": args.query,
        "cutoff": args.cutoff,
        "papers": kept[: args.max_results],
        "rejected": rejected,
    }
    write_payload(payload, args.out)
    # Search results are not citable until `accept` selects ids from --out.
    json.dump(payload, sys.stdout, indent=2)
    sys.stdout.write("\n")


def command_accept(args: argparse.Namespace) -> None:
    payload = json.loads(Path(args.src).read_text(encoding="utf-8"))
    by_id = {paper["arxiv_id"]: paper for paper in payload.get("papers", [])}
    wanted = [item.strip() for item in args.ids.split(",") if item.strip()]
    chosen = []
    missing = []
    for arxiv_id in wanted:
        paper = by_id.get(arxiv_id)
        if paper is None:
            missing.append(arxiv_id)
            continue
        if args.section:
            paper["found_in_section"] = args.section
        if args.reason:
            paper["reason"] = args.reason
        chosen.append(paper)
    emit(
        {
            "mode": "accept",
            "query": payload.get("query", ""),
            "cutoff": payload.get("cutoff", ""),
            "papers": chosen,
            "missing_ids": missing,
            "rejected": [],
        },
        args.merge,
        args.bib,
    )


def command_title(args: argparse.Namespace) -> None:
    raw = fetch_query(
        {
            "search_query": f'ti:"{args.title}"',
            "start": "0",
            "max_results": "5",
        }
    )
    fetched = parse_feed(raw)
    dated, rejected = prepare_hits(fetched, args.cutoff, args.section, args.reason or args.title)
    match, match_rejected = select_title_match(dated, args.title)
    papers = [match] if match else []
    emit(
        {
            "mode": "title",
            "query": args.title,
            "cutoff": args.cutoff,
            "papers": papers,
            "rejected": rejected + match_rejected,
        },
        args.merge,
        args.bib,
    )


def command_id(args: argparse.Namespace) -> None:
    arxiv_id = re.sub(r"v\d+$", "", args.arxiv_id)
    raw = fetch_query({"id_list": arxiv_id})
    fetched = parse_feed(raw)
    kept, rejected = prepare_hits(fetched, args.cutoff, args.section, args.reason or arxiv_id)
    emit(
        {"mode": "id", "query": arxiv_id, "cutoff": args.cutoff, "papers": kept[:1], "rejected": rejected},
        args.merge,
        args.bib,
    )


def command_self_check(_args: argparse.Namespace) -> None:
    assert cutoff_deadline("2024-11") == datetime(2024, 11, 1, tzinfo=timezone.utc)
    assert is_before_cutoff("2024-10-31T00:00:00Z", "2024-11")
    assert not is_before_cutoff("2024-11-01T00:00:00Z", "2024-11")
    assert is_before_cutoff("2017-06-12T17:57:34Z", "2024-11-01")
    assert not is_before_cutoff("2024-11-02T00:00:00Z", "2024-11-02")
    sample = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <title>Attention Is All You Need</title>
    <published>2017-06-12T17:57:34Z</published>
    <summary>The dominant sequence transduction models.</summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:primary_category term="cs.CL"/>
    <link title="pdf" href="https://arxiv.org/pdf/1706.03762" rel="related" type="application/pdf"/>
  </entry>
</feed>
"""
    parsed = parse_feed(sample)
    assert len(parsed) == 1
    assert parsed[0]["arxiv_id"] == "1706.03762"
    assert parsed[0]["authors"][0] == "Ashish Vaswani"
    assert citation_key(parsed[0]["authors"], 2017, parsed[0]["title"]) == "Vaswani2017AttentionAll"
    ratio = title_ratio("Attention Is All You Need", parsed[0]["title"])
    assert ratio == 1
    weak, rejected = select_title_match(parsed, "Unrelated Title About Cooking")
    assert weak is None and rejected
    near_miss = dict(parsed[0], title="Not All Attention Is All You Need", arxiv_id="2104.04692")
    exact = parsed[0]
    match, _ = select_title_match([near_miss, exact], "Attention Is All You Need")
    assert match is not None and match["arxiv_id"] == "1706.03762"
    missed, _ = select_title_match([near_miss], "Attention Is All You Need")
    assert missed is None

    import contextlib
    import io
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "candidates.json"
        src.write_text(
            json.dumps({"query": "attention", "cutoff": "2024-11", "papers": parsed, "rejected": []}),
            encoding="utf-8",
        )
        citation_map = Path(tmp) / "citation_map.json"
        bib = Path(tmp) / "references.bib"
        with contextlib.redirect_stdout(io.StringIO()):
            command_accept(
                argparse.Namespace(
                    src=str(src),
                    ids="1706.03762,9999.99999",
                    section="Introduction",
                    reason="test",
                    cutoff=None,
                    merge=str(citation_map),
                    bib=str(bib),
                )
            )
        saved = json.loads(citation_map.read_text(encoding="utf-8"))
        assert len(saved) == 1
        paper = next(iter(saved.values()))
        assert paper["arxiv_id"] == "1706.03762"
        assert paper["found_in_section"] == "Introduction"
        assert "Vaswani2017AttentionAll" in bib.read_text(encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            command_accept(
                argparse.Namespace(
                    src=str(src),
                    ids="1706.03762",
                    section="Introduction",
                    reason="test",
                    cutoff=None,
                    merge=str(citation_map),
                    bib=str(bib),
                )
            )
        assert len(json.loads(citation_map.read_text(encoding="utf-8"))) == 1
    print("ok")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Search arXiv and save citation records.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(target: argparse.ArgumentParser, require_cutoff: bool) -> None:
        target.add_argument("--cutoff", required=require_cutoff, help="YYYY-MM or YYYY-MM-DD exclusive upper bound")
        target.add_argument("--section", default="", help="Manuscript section this search is for")
        target.add_argument("--reason", default="", help="Why this search was issued")
        target.add_argument("--merge", help="Citation-map JSON to update")
        target.add_argument("--bib", help="BibTeX file to append new entries to")

    search = sub.add_parser("search", help="Keyword search; does not write the citation map")
    search.add_argument("--query", required=True)
    search.add_argument("--max-results", type=int, default=10)
    search.add_argument("--out", help="Also write the JSON payload to this path")
    add_common(search, True)
    search.set_defaults(func=command_search)

    accept = sub.add_parser("accept", help="Copy selected ids from a search payload into the citation map")
    accept.add_argument("--src", required=True, help="JSON file written by search --out")
    accept.add_argument("--ids", required=True, help="Comma-separated arXiv ids to keep")
    add_common(accept, False)
    accept.set_defaults(func=command_accept)

    title = sub.add_parser("title", help="Resolve one paper by title")
    title.add_argument("--title", required=True)
    add_common(title, True)
    title.set_defaults(func=command_title)

    by_id = sub.add_parser("id", help="Fetch one arXiv id")
    by_id.add_argument("--arxiv-id", required=True)
    add_common(by_id, True)
    by_id.set_defaults(func=command_id)

    check = sub.add_parser("self-check", help="Run offline checks")
    check.set_defaults(func=command_self_check)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except (urllib.error.URLError, TimeoutError, ET.ParseError, ValueError) as exc:
        print(f"arxiv_search failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
