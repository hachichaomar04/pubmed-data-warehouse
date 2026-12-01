"""Extract: PubMed XML files -> staging tables (raw text, no business rules).

    python -m pubmed_dwh.extract

Full load (V1): staging tables are truncated, every file is parsed (with the
repair rules of xml_repair), rows are bulk-loaded with COPY, and each file is
logged in meta.etl_file_log as valid / repaired / quarantined.
Duplicated PMIDs are kept in staging (with their source file) and removed in core.
"""

from __future__ import annotations

import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from json import dumps

import psycopg

from .config import settings
from .db import connect
from .xml_repair import parse_file

STAGING_COLUMNS: dict[str, list[str]] = {
    "stg_article": [
        "run_id", "source_file", "pmid", "medline_status", "publication_status", "pub_model",
        "article_title", "abstract_text", "abstract_is_structured", "doi",
        "pub_year", "pub_month", "pub_day", "pub_season", "medline_date",
        "created_year", "created_month", "created_day",
        "journal_nlm_id", "journal_title", "journal_iso_abbrev", "journal_medline_ta",
        "issn_print", "issn_electronic", "issn_linking", "journal_country",
    ],
    "stg_author": [
        "run_id", "pmid", "author_position", "last_name", "fore_name", "initials", "suffix",
        "collective_name", "orcid", "valid_yn", "affiliation", "nb_affiliations",
    ],
    "stg_mesh_heading": [
        "run_id", "pmid", "descriptor_ui", "descriptor_name", "descriptor_major_yn",
        "nb_qualifiers", "any_qualifier_major",
    ],
    "stg_keyword": ["run_id", "pmid", "keyword", "major_yn"],
    "stg_publication_type": ["run_id", "pmid", "ui", "type_name"],
    "stg_language": ["run_id", "pmid", "position", "code"],
}


def txt(el: ET.Element | None) -> str | None:
    """Full text of an element, including nested inline tags (<i>, <sup>...)."""
    if el is None:
        return None
    value = " ".join("".join(el.itertext()).split())
    return value or None


def article_rows(art: ET.Element, run_id: int, source_file: str) -> dict[str, list[tuple]]:
    mc = art.find("MedlineCitation")
    a = mc.find("Article")
    pmid = txt(mc.find("PMID"))
    journal = a.find("Journal")
    pub_date = journal.find("JournalIssue/PubDate") if journal is not None else None
    info = mc.find("MedlineJournalInfo")

    def pd(tag: str) -> str | None:
        return txt(pub_date.find(tag)) if pub_date is not None else None

    issn = {i.get("IssnType"): txt(i) for i in journal.findall("ISSN")} if journal is not None else {}
    ids = {i.get("IdType"): txt(i) for i in art.findall("PubmedData/ArticleIdList/ArticleId")}
    doi = ids.get("doi") or next(
        (txt(e) for e in a.findall("ELocationID") if e.get("EIdType") == "doi"), None)

    sections = a.findall("Abstract/AbstractText")
    abstract = "\n".join(
        f"{s.get('Label')}: {txt(s) or ''}" if s.get("Label") else (txt(s) or "") for s in sections
    ) or None

    rows: dict[str, list[tuple]] = defaultdict(list)
    rows["stg_article"].append((
        run_id, source_file, pmid, mc.get("Status"), txt(art.find("PubmedData/PublicationStatus")),
        a.get("PubModel"), txt(a.find("ArticleTitle")), abstract,
        ("Y" if any(s.get("Label") for s in sections) else "N") if sections else None, doi,
        pd("Year"), pd("Month"), pd("Day"), pd("Season"), pd("MedlineDate"),
        txt(mc.find("DateCreated/Year")), txt(mc.find("DateCreated/Month")), txt(mc.find("DateCreated/Day")),
        txt(info.find("NlmUniqueID")), txt(journal.find("Title")), txt(journal.find("ISOAbbreviation")),
        txt(info.find("MedlineTA")), issn.get("Print"), issn.get("Electronic"),
        txt(info.find("ISSNLinking")), txt(info.find("Country")),
    ))

    for pos, au in enumerate(a.findall("AuthorList/Author"), 1):
        affs = au.findall("AffiliationInfo/Affiliation")
        orcid = next((txt(i) for i in au.findall("Identifier") if i.get("Source") == "ORCID"), None)
        rows["stg_author"].append((
            run_id, pmid, pos, txt(au.find("LastName")), txt(au.find("ForeName")), txt(au.find("Initials")),
            txt(au.find("Suffix")), txt(au.find("CollectiveName")), orcid, au.get("ValidYN"),
            txt(affs[0]) if affs else None, len(affs),
        ))

    for mh in mc.findall("MeshHeadingList/MeshHeading"):
        d = mh.find("DescriptorName")
        quals = mh.findall("QualifierName")
        rows["stg_mesh_heading"].append((
            run_id, pmid, d.get("UI"), txt(d), d.get("MajorTopicYN"),
            len(quals), any(q.get("MajorTopicYN") == "Y" for q in quals),
        ))

    for kw in mc.findall("KeywordList/Keyword"):
        rows["stg_keyword"].append((run_id, pmid, txt(kw), kw.get("MajorTopicYN")))
    for p in a.findall("PublicationTypeList/PublicationType"):
        rows["stg_publication_type"].append((run_id, pmid, p.get("UI"), txt(p)))
    for pos, lang in enumerate(a.findall("Language"), 1):
        rows["stg_language"].append((run_id, pmid, pos, txt(lang)))
    return rows


def copy_rows(conn: psycopg.Connection, table: str, rows: list[tuple]) -> None:
    cols = STAGING_COLUMNS[table]
    with conn.cursor().copy(f"COPY staging.{table} ({', '.join(cols)}) FROM STDIN") as cp:
        for r in rows:
            cp.write_row(r)


def run_extract(conn: psycopg.Connection, run_id: int) -> dict:
    files = sorted(settings.data_dir.glob("*.xml"))
    buffer: dict[str, list[tuple]] = defaultdict(list)
    file_log: list[tuple] = []

    for path in files:
        parsed = parse_file(path)
        pmids = []
        for art in parsed.articles:
            for table, rows in article_rows(art, run_id, path.name).items():
                buffer[table].extend(rows)
            pmids.append(art.findtext("MedlineCitation/PMID"))
        file_log.append((run_id, path.name, parsed.status, "+".join(parsed.rules) or None,
                         len(parsed.articles), parsed.nb_book_articles, ",".join(pmids) or None, parsed.error))

    for table in STAGING_COLUMNS:
        conn.execute(f"TRUNCATE staging.{table}")
        copy_rows(conn, table, buffer[table])

    with conn.cursor().copy(
        "COPY meta.etl_file_log (run_id, file_name, status, repair_rules, nb_articles, "
        "nb_skipped_book_articles, pmids, error_message) FROM STDIN"
    ) as cp:
        for r in file_log:
            cp.write_row(r)

    status_counts: dict[str, int] = defaultdict(int)
    for r in file_log:
        status_counts[r[2]] += 1
    return {
        "files": len(files),
        "files_by_status": dict(status_counts),
        "staging_rows": {t: len(buffer[t]) for t in STAGING_COLUMNS},
    }


def main() -> int:
    t0 = time.perf_counter()
    with connect() as conn:
        run_id = conn.execute("INSERT INTO meta.etl_run DEFAULT VALUES RETURNING run_id").fetchone()[0]
        conn.commit()
        try:
            counts = run_extract(conn, run_id)
            conn.execute(
                "UPDATE meta.etl_run SET finished_at = now(), status = 'success', row_counts = %s WHERE run_id = %s",
                (dumps({"extract": counts}), run_id))
            conn.commit()
        except Exception as exc:
            conn.rollback()
            conn.execute("UPDATE meta.etl_run SET finished_at = now(), status = 'failed', error_message = %s "
                         "WHERE run_id = %s", (str(exc)[:2000], run_id))
            conn.commit()
            raise

    print(f"Run {run_id} — extract done in {time.perf_counter() - t0:.1f}s")
    print(f"  files: {counts['files']}  {counts['files_by_status']}")
    for table, n in counts["staging_rows"].items():
        print(f"  staging.{table:<22} {n:>7} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
