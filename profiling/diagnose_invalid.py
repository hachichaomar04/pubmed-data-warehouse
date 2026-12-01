"""Diagnose the XML files that fail to parse and test safe, rule-based repairs.

For every file that is not well-formed XML, the script applies a fixed sequence
of repair rules (each one targets a defect observed during profiling), records
which rules were needed, and checks whether the repaired document is complete.

Outputs (read-only on the source folder):
  - docs/profiling/invalid_files.csv : one row per invalid file
  - console summary by category

Usage:
    python profiling/diagnose_invalid.py [--data-dir data] [--out-dir docs/profiling]
"""

from __future__ import annotations

import argparse
import csv
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

REQUIRED_PATHS = [
    "MedlineCitation/PMID",
    "MedlineCitation/DateCreated",
    "MedlineCitation/Article/Journal",
    "MedlineCitation/Article/ArticleTitle",
    "MedlineCitation/MedlineJournalInfo",
    "PubmedData/ArticleIdList",
]


def decode(raw: bytes) -> tuple[str, list[str]]:
    """Files start with a UTF-8 BOM and have no XML declaration.

    'utf-8-sig' strips the BOM; a few files are actually cp1252 (e.g. '©').
    """
    try:
        return raw.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return raw.decode("cp1252").lstrip("﻿ï»¿"), ["encoding_cp1252"]


def repair(text: str) -> tuple[str, list[str]]:
    rules: list[str] = []

    # R1 - first '<' of the root tag missing ("PubmedArticleSet>")
    if text.startswith("PubmedArticleSet>"):
        text = "<" + text
        rules.append("missing_lt_root")

    # R2 - '</PubmedArticleSet>' written instead of '<PubmedArticle>' before an
    #      article (line 2, or between two articles of a multi-article file)
    fixed = re.sub(r"</PubmedArticleSet>(\s*<MedlineCitation)", r"<PubmedArticle>\1", text)
    if fixed != text:
        text = fixed
        rules.append("misplaced_root_close")

    # R3 - unescaped '<' in text content (e.g. "PSA <0.5 ng/ml")
    fixed = re.sub(r"<(?=[\s\d=.])", "&lt;", text)
    if fixed != text:
        text = fixed
        rules.append("unescaped_lt")

    # R4 - broken tail: anything after the last </PubmedArticle> is rebuilt
    last = text.rfind("</PubmedArticle>")
    if last != -1:
        tail = text[last + len("</PubmedArticle>"):]
        if tail.strip() != "</PubmedArticleSet>":
            text = text[: last + len("</PubmedArticle>")] + "\n</PubmedArticleSet>\n"
            rules.append("broken_tail")
    return text, rules


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out-dir", default="docs/profiling")
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for f in sorted(Path(args.data_dir).glob("*.xml")):
        raw = f.read_bytes()
        try:
            ET.fromstring(raw)
            continue  # valid file, nothing to diagnose
        except ET.ParseError as exc:
            original_error = str(exc)

        text, rules = decode(raw)
        text, more = repair(text)
        rules += more
        pmid = re.search(r"<PMID[^>]*>(\d+)</PMID>", text)
        row = {
            "file": f.name,
            "original_error": original_error,
            "rules_applied": "+".join(rules),
            "pmid_found": pmid.group(1) if pmid else "",
            "has_closing_article": "</PubmedArticle>" in text,
        }
        try:
            root = ET.fromstring(text)
            art = root.find("PubmedArticle")
            missing = [p for p in REQUIRED_PATHS if art is None or art.find(p) is None]
            row["status"] = "repaired_complete" if not missing else "repaired_but_incomplete"
            row["missing_sections"] = ";".join(missing)
        except ET.ParseError as exc:
            if "</PubmedArticle>" not in text:
                row["status"] = "truncated (end of file lost)"
            else:
                row["status"] = "content_lost (fragment missing/spliced)"
            row["missing_sections"] = str(exc)
        rows.append(row)

    with open(out_dir / "invalid_files.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["file"])
        w.writeheader()
        w.writerows(rows)

    print(f"Invalid files: {len(rows)}")
    print("By status:")
    for k, v in Counter(r["status"] for r in rows).most_common():
        print(f"  {v:4d}  {k}")
    print("Repair rules used (repaired files):")
    for k, v in Counter(r["rules_applied"] for r in rows if r["status"].startswith("repaired")).most_common():
        print(f"  {v:4d}  {k or '(none)'}")
    print(f"Invalid files with a recoverable PMID: {sum(1 for r in rows if r['pmid_found'])}")


if __name__ == "__main__":
    main()
