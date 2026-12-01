# Data Profiling Report — PubMed XML source

> Generated from `profiling/profile_xml.py` and `profiling/diagnose_invalid.py`
> (read-only scan of `data/`, Python standard library only).
> Raw outputs: [`profiling_report.json`](profiling_report.json),
> [`element_paths.csv`](element_paths.csv), [`invalid_files.csv`](invalid_files.csv).

## 1. Source overview

| Metric | Value |
|---|---|
| Files | 4,036 XML files (53.8 MB, median 11.5 KB, max 213 KB) |
| Format | PubMed/MEDLINE `PubmedArticleSet`, UTF-8 **with BOM**, no XML declaration |
| Well-formed files | 3,883 (96.2 %) |
| Malformed files | **153 (3.8 %)** — see §2 |
| Articles in well-formed files | 3,883 (1 per file) + 3 `PubmedBookArticle` |
| Distinct PMIDs (well-formed) | 3,882 (1 duplicate: `1116.xml` / `1117.xml`, identical content) |
| Publication years | 2012–2016 (2013: 1,670 · 2015: 1,343 · 2014: 374 · 2016: 315) |
| Journals (NlmUniqueID) | 1,062 |
| Authors (person entries) | 28,640 (+71 collective/group authors) |
| Distinct MeSH descriptors | 3,924 |
| Domain | Dominated by urologic oncology (top MeSH: *Prostatic Neoplasms*, 1,931 articles) |

## 2. Malformed files — diagnosis and repair strategy

All 153 malformed files were classified by applying deterministic repair rules
and re-parsing the result.

| Defect | Files | Repair rule | Safe? |
|---|---:|---|---|
| `</PubmedArticleSet>` written instead of `<PubmedArticle>` | 50 | replace before `<MedlineCitation>` | ✅ |
| Broken end of file (junk / `<PubmedArticle>` instead of `</PubmedArticleSet>`) | 52 | rebuild tail after last `</PubmedArticle>` | ✅ |
| File encoded in cp1252 instead of UTF-8 (`©`, accents) | 17 | decode as cp1252 | ✅ |
| Missing `<` on root tag (`PubmedArticleSet>`) | 11 | prepend `<` | ✅ |
| Unescaped `<` in text (`PSA <0.5 ng/ml`) | 2 | escape as `&lt;` | ✅ |
| **Truncated file** (end of document lost) | 17 | none — quarantined | ❌ |
| **Fragment missing / spliced** (part of the article cut out) | 33 | none — quarantined | ❌ |

Result:

- **103 files repaired** → **132 articles** recovered (29 repaired files contain **2 articles**).
- **30 of those articles duplicate a well-formed file** with strictly identical content.
- **50 files quarantined** (1.2 % of files). Their PMIDs are logged; none of them exists elsewhere in the dataset.

➡️ **Expected load: 3,882 + 102 = 3,984 distinct articles.**

## 3. Data quality findings (well-formed files)

| # | Area | Finding | Impact | ETL rule |
|---|---|---|---|---|
| Q1 | Identity | Same PMID in several files (31 cases) | Double counting | Deduplicate on PMID (content verified identical) |
| Q2 | Scope | 3 `PubmedBookArticle` (book chapters, no journal) | Different entity | Excluded from V1, counted in load log |
| Q3 | Publication date | 4 formats: Y-M (57 %), Y only (20 %), Y-M-D (18 %), `MedlineDate` free text (4 %, e.g. `2015 Jul-Aug`) + `Season` | No exact date | Derive `year` (always), `month` (nullable), and `date_precision` flag |
| Q4 | Month | Text abbreviations (`Feb`) | Type conversion | Map Jan..Dec → 1..12 |
| Q5 | Language | Case variants `eng`/`ENG`, `spa`/`SPA`; 29 articles have 2 languages | Split categories | Lower-case; bridge table for multi-language |
| Q6 | Publication type | `Journal Article` vs `JOURNAL ARTICLE` (publisher records) | Split categories | Normalise case against the official list |
| Q7 | Journal | ISSN missing (5) and Print/Electronic varies; title variants (`espan~olas`) | Unstable key | Natural key = **NlmUniqueID** (100 % filled); keep one canonical title |
| Q8 | Journal country | Missing for 185 publisher-supplied records | Nulls | `Unknown` member |
| Q9 | Authors | No reliable ID (ORCID 0.2 %); homonyms (`Wang Y` × 44) | Author identity is ambiguous | V1 key = normalised `LastName + ForeName`; limitation documented (V2: disambiguation) |
| Q10 | Authors | 6 articles without author list; 71 collective authors | Nulls / non-person | Collective authors stored separately (`is_collective`) |
| Q11 | Affiliations | Only 54 % of authors have one; 1–6 per author; 2,073 contain e-mails; 1,555 hold several institutions (`;`) | Partial coverage | Keep first affiliation per author, strip e-mails |
| Q12 | Country (from affiliation) | 659 distinct raw values: `USA` / `United States` / `United States of America` / US states (`New York`, `California`…); `P.R. China`; `España`… | Wrong country counts | Rule-based mapping table → ISO country |
| Q13 | MeSH | 33 % of articles have no MeSH (`In-Process`, `Publisher` status) | Topic analysis biased | Use author keywords (53 % of articles) as a complement; filter on `has_mesh` |
| Q14 | DOI | Prefix `DOI:` in some values | Bad identifier | Strip prefix; validate `^10\.\d{4,9}/` |
| Q15 | Abstract | 11 missing; 46 % structured with ~15 label variants | Text only | Concatenate sections; not modelled as a dimension |

## 4. Implications for the dimensional model

- **Grain of the fact table**: one row per article (`PMID`).
  Measures: `nb_authors`, `nb_affiliations`, `nb_countries`, `nb_mesh`, `nb_keywords`, `is_international_collab`.
- **Bridge tables** for many-to-many: article ↔ author (with position, first/last author),
  article ↔ MeSH (major topic flag), article ↔ publication type, article ↔ keyword, article ↔ language.
- **Date dimension** at month grain, with a year-only member for imprecise dates.
- **Collaboration analysis** is derived from the article–author bridge (co-author pairs) and from
  author countries (international collaboration).
- **Time-series caution**: data covers 2012–2016 and is unevenly distributed (2013 and 2015 dominate)
  — trends must be read as a sample, not as a census of PubMed.
