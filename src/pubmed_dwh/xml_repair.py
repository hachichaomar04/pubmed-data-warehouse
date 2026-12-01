"""Read a PubMed XML file, repairing the known defects of the source.

Every rule targets a defect measured during profiling
(docs/profiling/DATA_PROFILING.md §2). Rules are deterministic and only
touch markup, never article content. A file that still fails after the
rules, or whose articles miss mandatory sections, is quarantined.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

# Sections every loaded article must contain
REQUIRED_PATHS = (
    "MedlineCitation/PMID",
    "MedlineCitation/DateCreated",
    "MedlineCitation/Article/Journal",
    "MedlineCitation/Article/ArticleTitle",
    "MedlineCitation/MedlineJournalInfo",
)


@dataclass
class ParsedFile:
    file_name: str
    status: str                                  # valid | repaired | quarantined
    rules: list[str] = field(default_factory=list)
    articles: list[ET.Element] = field(default_factory=list)
    nb_book_articles: int = 0                    # <PubmedBookArticle>, out of V1 scope
    error: str | None = None


def decode(raw: bytes) -> tuple[str, list[str]]:
    """Files start with a UTF-8 BOM; a few are actually cp1252."""
    try:
        return raw.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        return raw.decode("cp1252").lstrip("﻿ï»¿"), ["encoding_cp1252"]


def repair(text: str) -> tuple[str, list[str]]:
    """Apply the markup repair rules; return the new text and the rules used."""
    rules: list[str] = []

    # R1 - first '<' of the root tag missing ("PubmedArticleSet>")
    if text.startswith("PubmedArticleSet>"):
        text = "<" + text
        rules.append("missing_lt_root")

    # R2 - '</PubmedArticleSet>' written instead of '<PubmedArticle>' before an article
    fixed = re.sub(r"</PubmedArticleSet>(\s*<MedlineCitation)", r"<PubmedArticle>\1", text)
    if fixed != text:
        text = fixed
        rules.append("misplaced_root_close")

    # R3 - unescaped '<' in text content (e.g. "PSA <0.5 ng/ml")
    fixed = re.sub(r"<(?=[\s\d=.])", "&lt;", text)
    if fixed != text:
        text = fixed
        rules.append("unescaped_lt")

    # R4 - broken tail: everything after the last </PubmedArticle> is rebuilt
    last = text.rfind("</PubmedArticle>")
    if last != -1:
        end = last + len("</PubmedArticle>")
        if text[end:].strip() != "</PubmedArticleSet>":
            text = text[:end] + "\n</PubmedArticleSet>\n"
            rules.append("broken_tail")
    return text, rules


def _complete(article: ET.Element) -> bool:
    return all(article.find(p) is not None for p in REQUIRED_PATHS)


def parse_file(path: Path) -> ParsedFile:
    raw = path.read_bytes()
    result = ParsedFile(file_name=path.name, status="valid")

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as first_error:
        text, rules = decode(raw)
        text, more = repair(text)
        result.rules = rules + more
        try:
            root = ET.fromstring(text)
            result.status = "repaired"
        except ET.ParseError as exc:
            result.status = "quarantined"
            truncated = "</PubmedArticle>" not in text
            result.error = (f"{'truncated file' if truncated else 'fragment missing'}: "
                            f"{first_error} / after repair: {exc}")
            return result

    result.articles = root.findall("PubmedArticle")
    result.nb_book_articles = len(root.findall("PubmedBookArticle"))
    incomplete = [a for a in result.articles if not _complete(a)]
    if incomplete or not result.articles and not result.nb_book_articles:
        result.status = "quarantined"
        result.error = "article with missing mandatory sections" if incomplete else "no article found"
        result.articles = []
    return result
