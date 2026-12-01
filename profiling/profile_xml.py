"""Data profiling of the PubMed XML source files.

Scans every XML file in the source folder (read-only) and produces:
  - docs/profiling/profiling_report.json : raw metrics
  - docs/profiling/element_paths.csv     : fill rate of every XML path

Usage:
    python profiling/profile_xml.py [--data-dir data] [--out-dir docs/profiling]

Only the Python standard library is used, so it runs without any install.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def text(el: ET.Element | None) -> str | None:
    """Full text of an element (including nested tags such as <i>, <sup>)."""
    if el is None:
        return None
    value = "".join(el.itertext()).strip()
    return value or None


def stats(values: list[int]) -> dict:
    if not values:
        return {}
    s = sorted(values)
    return {
        "min": s[0],
        "p50": statistics.median(s),
        "p95": s[int(len(s) * 0.95) - 1] if len(s) > 1 else s[0],
        "max": s[-1],
        "mean": round(statistics.mean(s), 2),
    }


def walk_paths(el: ET.Element, prefix: str, seen: set[str]) -> None:
    """Collect every element path and attribute path present in an article."""
    path = f"{prefix}/{el.tag}"
    seen.add(path)
    for attr in el.attrib:
        seen.add(f"{path}/@{attr}")
    for child in el:
        walk_paths(child, path, seen)


def classify_pubdate(pd: ET.Element | None) -> str:
    if pd is None:
        return "missing"
    if pd.find("MedlineDate") is not None:
        return "MedlineDate (free text)"
    parts = [p for p in ("Year", "Month", "Day") if pd.find(p) is not None]
    if parts == ["Year", "Month", "Day"]:
        return "Year-Month-Day"
    if parts == ["Year", "Month"]:
        return "Year-Month"
    if parts == ["Year"]:
        return "Year only"
    if pd.find("Season") is not None:
        return "Year-Season"
    return "other:" + "-".join(parts)


def month_format(value: str | None) -> str:
    if value is None:
        return "none"
    if value in MONTHS:
        return "abbrev (Jan..Dec)"
    if value.isdigit():
        return "numeric"
    return "other"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out-dir", default="docs/profiling")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(data_dir.glob("*.xml"))
    m: dict = defaultdict(Counter)  # generic counters
    path_presence: Counter = Counter()
    parse_errors: list[dict] = []
    pmid_files: dict[str, list[str]] = defaultdict(list)
    articles_per_file: list[int] = []
    file_sizes: list[int] = []
    authors_per_article: list[int] = []
    mesh_per_article: list[int] = []
    affil_per_author: list[int] = []
    abstract_len: list[int] = []
    title_len: list[int] = []
    examples: dict[str, list] = defaultdict(list)
    journals: dict[str, str] = {}
    author_names: Counter = Counter()
    n_articles = 0

    def example(key: str, value, limit: int = 8) -> None:
        if len(examples[key]) < limit and value not in examples[key]:
            examples[key].append(value)

    for f in files:
        file_sizes.append(f.stat().st_size)
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError as exc:
            parse_errors.append({"file": f.name, "error": str(exc)})
            continue

        m["root_tag"][root.tag] += 1
        children = list(root)
        m["article_container_tags"].update(c.tag for c in children)
        arts = root.findall("PubmedArticle")
        articles_per_file.append(len(arts))

        for art in arts:
            n_articles += 1
            seen: set[str] = set()
            walk_paths(art, "", seen)
            path_presence.update(seen)

            mc = art.find("MedlineCitation")
            a = mc.find("Article") if mc is not None else None
            pmid = text(mc.find("PMID")) if mc is not None else None
            if pmid:
                pmid_files[pmid].append(f.name)
                if not pmid.isdigit():
                    example("non_numeric_pmid", pmid)
            else:
                m["quality"]["missing_pmid"] += 1

            m["medline_status"][mc.get("Status") if mc is not None else None] += 1
            m["publication_status"][text(art.find("PubmedData/PublicationStatus"))] += 1

            # ---- Dates
            pd = a.find("Journal/JournalIssue/PubDate") if a is not None else None
            kind = classify_pubdate(pd)
            m["pubdate_format"][kind] += 1
            if pd is not None:
                if pd.find("MedlineDate") is not None:
                    example("medline_date_values", text(pd.find("MedlineDate")))
                m["pubdate_month_format"][month_format(text(pd.find("Month")))] += 1
                if pd.find("Season") is not None:
                    example("season_values", text(pd.find("Season")))
                y = text(pd.find("Year"))
                if y:
                    m["pubdate_year"][y] += 1
            for dtag in ("DateCreated", "DateCompleted", "DateRevised"):
                m["date_fields_present"][dtag] += mc.find(dtag) is not None
            ad = a.find("ArticleDate") if a is not None else None
            m["date_fields_present"]["ArticleDate (electronic)"] += ad is not None
            if mc is not None and mc.find("DateCreated/Year") is not None:
                m["datecreated_year"][text(mc.find("DateCreated/Year"))] += 1

            # ---- Journal
            if a is not None:
                j = a.find("Journal")
                issns = j.findall("ISSN") if j is not None else []
                m["journal_issn_count"][len(issns)] += 1
                m["journal_issn_type"].update(i.get("IssnType") for i in issns)
                linking = text(mc.find("MedlineJournalInfo/ISSNLinking"))
                nlm_id = text(mc.find("MedlineJournalInfo/NlmUniqueID"))
                m["journal_keys_present"]["NlmUniqueID"] += nlm_id is not None
                m["journal_keys_present"]["ISSNLinking"] += linking is not None
                jt = text(j.find("Title")) if j is not None else None
                if nlm_id:
                    if nlm_id in journals and journals[nlm_id] != jt:
                        example("journal_title_conflicts", (nlm_id, journals[nlm_id], jt))
                    journals[nlm_id] = jt
                m["journal_country"][text(mc.find("MedlineJournalInfo/Country"))] += 1
                m["pub_model"][a.get("PubModel")] += 1

                # ---- Title / abstract
                t = text(a.find("ArticleTitle"))
                if t:
                    title_len.append(len(t))
                    if t.startswith("["):
                        m["quality"]["title_translated_brackets"] += 1
                else:
                    m["quality"]["missing_title"] += 1
                abs_parts = a.findall("Abstract/AbstractText")
                if not abs_parts:
                    m["abstract"]["missing"] += 1
                elif any(p.get("Label") for p in abs_parts):
                    m["abstract"]["structured (labelled sections)"] += 1
                else:
                    m["abstract"]["plain"] += 1
                if abs_parts:
                    abstract_len.append(sum(len(text(p) or "") for p in abs_parts))
                    m["abstract_labels"].update(p.get("Label") for p in abs_parts if p.get("Label"))
                if a.find("VernacularTitle") is not None:
                    m["quality"]["has_vernacular_title"] += 1

                # ---- Identifiers
                ids = {i.get("IdType"): text(i) for i in art.findall("PubmedData/ArticleIdList/ArticleId")}
                m["article_id_types"].update(ids.keys())
                doi = ids.get("doi")
                if doi and not re.match(r"^10\.\d{4,9}/\S+$", doi):
                    example("suspicious_doi", doi)

                # ---- Language / publication types
                langs = [text(l) for l in a.findall("Language")]
                m["language_count"][len(langs)] += 1
                m["language"].update(langs)
                m["publication_type"].update(text(p) for p in a.findall("PublicationTypeList/PublicationType"))

                # ---- Authors
                al = a.find("AuthorList")
                authors = al.findall("Author") if al is not None else []
                if al is None:
                    m["quality"]["no_author_list"] += 1
                else:
                    m["author_list_complete"][al.get("CompleteYN")] += 1
                authors_per_article.append(len(authors))
                for pos, au in enumerate(authors, 1):
                    if au.find("CollectiveName") is not None:
                        m["author_kind"]["collective (group)"] += 1
                        example("collective_names", text(au.find("CollectiveName")))
                        continue
                    m["author_kind"]["person"] += 1
                    m["author_valid"][au.get("ValidYN")] += 1
                    ln, fn = text(au.find("LastName")), text(au.find("ForeName"))
                    ini = text(au.find("Initials"))
                    m["author_fields"]["LastName"] += ln is not None
                    m["author_fields"]["ForeName"] += fn is not None
                    m["author_fields"]["Initials"] += ini is not None
                    m["author_fields"]["Suffix"] += au.find("Suffix") is not None
                    idents = au.findall("Identifier")
                    m["author_fields"]["Identifier (ORCID…)"] += bool(idents)
                    m["author_identifier_source"].update(i.get("Source") for i in idents)
                    affs = au.findall("AffiliationInfo")
                    affil_per_author.append(len(affs))
                    if affs:
                        aff = text(affs[0].find("Affiliation")) or ""
                        if "@" in aff:
                            m["affiliation"]["contains_email"] += 1
                        m["affiliation"]["first_author_has_affil" if pos == 1 else "other_author_has_affil"] += 1
                        if ";" in aff:
                            m["affiliation"]["multiple_in_one_string (;)"] += 1
                        last_seg = aff.rstrip(". ").split(",")[-1].strip()
                        last_seg = re.sub(r"\S+@\S+", "", last_seg).replace("Electronic address:", "").strip(" .")
                        m["affiliation_last_segment"][last_seg] += 1
                    if ln:
                        author_names[f"{ln}|{ini}"] += 1

                # ---- MeSH / keywords / chemicals / grants
                mesh = mc.findall("MeshHeadingList/MeshHeading")
                mesh_per_article.append(len(mesh))
                for mh in mesh:
                    d = mh.find("DescriptorName")
                    m["mesh_descriptor"][text(d)] += 1
                    m["mesh_major_topic_descriptor"][d.get("MajorTopicYN")] += 1
                    m["mesh_has_ui"][d.get("UI") is not None] += 1
                    m["mesh_qualifier_count"][len(mh.findall("QualifierName"))] += 1
                kws = mc.findall("KeywordList/Keyword")
                m["keywords"]["articles_with_keywords"] += bool(kws)
                m["keywords"]["total_keywords"] += len(kws)
                m["other_lists"]["ChemicalList"] += mc.find("ChemicalList") is not None
                m["other_lists"]["GrantList"] += a.find("GrantList") is not None
                m["other_lists"]["CommentsCorrectionsList"] += mc.find("CommentsCorrectionsList") is not None
                m["other_lists"]["ReferenceList"] += art.find("PubmedData/ReferenceList") is not None

    duplicates = {p: fs for p, fs in pmid_files.items() if len(fs) > 1}
    total_persons = m["author_kind"]["person"]

    report = {
        "files": {
            "count": len(files),
            "parse_errors": parse_errors,
            "size_bytes": stats(file_sizes),
            "total_mb": round(sum(file_sizes) / 1024 / 1024, 2),
            "root_tag": dict(m["root_tag"]),
            "children_of_root": dict(m["article_container_tags"]),
            "articles_per_file": dict(Counter(articles_per_file)),
        },
        "articles": {
            "count": n_articles,
            "distinct_pmid": len(pmid_files),
            "duplicate_pmid_count": len(duplicates),
            "duplicate_pmid_examples": dict(list(duplicates.items())[:10]),
            "medline_status": dict(m["medline_status"]),
            "publication_status": dict(m["publication_status"]),
            "pub_model": dict(m["pub_model"]),
            "title_length": stats(title_len),
            "abstract": dict(m["abstract"]),
            "abstract_length": stats(abstract_len),
            "top_abstract_labels": m["abstract_labels"].most_common(15),
            "article_id_types": dict(m["article_id_types"]),
            "quality": dict(m["quality"]),
        },
        "dates": {
            "pubdate_format": dict(m["pubdate_format"]),
            "pubdate_month_format": dict(m["pubdate_month_format"]),
            "pubdate_year": dict(sorted(m["pubdate_year"].items())),
            "datecreated_year": dict(sorted(m["datecreated_year"].items())),
            "date_fields_present": dict(m["date_fields_present"]),
        },
        "journal": {
            "distinct_nlm_unique_id": len(journals),
            "issn_count_per_article": dict(m["journal_issn_count"]),
            "issn_types": dict(m["journal_issn_type"]),
            "keys_present": dict(m["journal_keys_present"]),
            "top_countries": m["journal_country"].most_common(15),
        },
        "language": {"count_per_article": dict(m["language_count"]), "values": m["language"].most_common(20)},
        "publication_type": {"distinct": len(m["publication_type"]), "top": m["publication_type"].most_common(20)},
        "authors": {
            "per_article": stats(authors_per_article),
            "articles_without_authors": authors_per_article.count(0),
            "kind": dict(m["author_kind"]),
            "valid_yn": dict(m["author_valid"]),
            "author_list_complete_yn": dict(m["author_list_complete"]),
            "field_fill_rate_pct": {k: round(100 * v / total_persons, 1) for k, v in m["author_fields"].items()} if total_persons else {},
            "identifier_sources": dict(m["author_identifier_source"]),
            "distinct_lastname_initials": len(author_names),
            "top_lastname_initials": author_names.most_common(15),
        },
        "affiliations": {
            "per_author": dict(Counter(affil_per_author)),
            "pct_authors_with_affiliation": round(100 * sum(1 for x in affil_per_author if x) / len(affil_per_author), 1) if affil_per_author else 0,
            "flags": dict(m["affiliation"]),
            "top_last_segment (country candidate)": m["affiliation_last_segment"].most_common(40),
            "distinct_last_segment": len(m["affiliation_last_segment"]),
        },
        "mesh": {
            "per_article": stats(mesh_per_article),
            "articles_without_mesh": mesh_per_article.count(0),
            "distinct_descriptors": len(m["mesh_descriptor"]),
            "top_descriptors": m["mesh_descriptor"].most_common(25),
            "descriptor_major_topic": dict(m["mesh_major_topic_descriptor"]),
            "descriptor_has_ui": {str(k): v for k, v in m["mesh_has_ui"].items()},
            "qualifiers_per_heading": dict(m["mesh_qualifier_count"]),
        },
        "keywords": dict(m["keywords"]),
        "other_lists_present": dict(m["other_lists"]),
        "examples": dict(examples),
    }

    (out_dir / "profiling_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    with open(out_dir / "element_paths.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "articles_with_path", "fill_rate_pct"])
        for path, cnt in sorted(path_presence.items()):
            w.writerow([path, cnt, round(100 * cnt / n_articles, 2) if n_articles else 0])

    print(f"Files: {len(files)} | articles: {n_articles} | parse errors: {len(parse_errors)} "
          f"| duplicate PMIDs: {len(duplicates)}")
    print(f"Report written to {out_dir.resolve()}")


if __name__ == "__main__":
    main()
