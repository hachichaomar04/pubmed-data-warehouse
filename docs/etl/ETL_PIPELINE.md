# ETL Pipeline (V1)

> Model: [DATA_MODEL.md](../model/DATA_MODEL.md) · Profiling: [DATA_PROFILING.md](../profiling/DATA_PROFILING.md) · Verification guide (FR): [VERIFICATION.fr.md](VERIFICATION.fr.md)

## Run it

```powershell
python -m pubmed_dwh.bootstrap   # once: role + database + unaccent (asks the postgres password)
python -m pubmed_dwh.init_db     # create / update all objects from sql/ddl/*.sql (idempotent)
python -m pubmed_dwh.pipeline    # extract -> transform -> 18 data-quality checks (~30 s)
pytest                           # unit tests of the XML repair rules
```

The whole run is **one transaction**: if a step fails, nothing is changed and the run is
marked `failed` in `meta.etl_run`. If a data-quality check fails, data is kept for
investigation, the run is marked `failed` and the command exits with code 1.

## Steps

| Step | Code | What it does |
|---|---|---|
| Extract | `src/pubmed_dwh/xml_repair.py`, `extract.py` | Parse each XML file; repair the 5 known markup defects; quarantine truncated / fragment-missing files; bulk-load 6 `staging` tables with `COPY`; one `meta.etl_file_log` row per file |
| Reference data | `seeds/*.csv`, `sql/transform/10_*` | 249 ISO countries + continents, ~240 manual country aliases (US states, Canadian provinces, `P.R. China`, `España`…), 48 languages, 39 publication types with categories |
| Core | `sql/transform/2*_*.sql` | Dedup on PMID, typed partial dates with precision flag, clean DOI, author natural key, affiliation parsing (country / institution / city) |
| Mart | `sql/transform/3*_*.sql` | Full reload of 10 dimensions (each with a `-1` Unknown member), 2 facts, 3 bridges |
| Quality | `src/pubmed_dwh/quality.py` | 18 checks written to `meta.dq_check_result` |

## Country detection from free-text affiliations

1. Remove e-mails, `Electronic address:` and parenthesised initials; split on `;` (institutions) then `,` (segments).
2. Normalise each segment (`ref.norm_text`: lower case, no accents, letters only).
3. A segment matches an alias if the alias equals the whole segment, its last 1–4 words
   (state abbreviations such as `TX` only as the very last word) or its first 1–4 words (country names only,
   e.g. `Canada V6H 3Z6`).
4. Keep the **first institution part** that contains a country, and inside it the **last** matching segment.

Result on the current data: **98.2 %** of signatures with an affiliation get a country;
the rest genuinely contain no country (`Peter MacCallum Cancer Centre`, `University of Massachusetts Amherst`).
Institution and city are found for ~94 % of affiliations (heuristic, see limitation L3).

## Latest run (reference figures)

| Item | Rows |
|---|---:|
| Files: valid / repaired / quarantined | 3,883 / 103 / 50 |
| `fact_article` (distinct PMIDs) | 3,984 |
| `fact_authorship` (signatures) | 29,438 |
| `bridge_article_mesh` / `_keyword` / `_publication_type` | 36,238 / 12,734 / 7,912 |
| `dim_author` / `dim_affiliation` / `dim_journal` / `dim_mesh` | 23,366 / 8,769 / 1,074 / 3,945 |
| Data-quality checks | 18 / 18 passed |

## Data-quality checks

| Group | Checks |
|---|---|
| Reconciliation | every file logged; valid + repaired + quarantined = files; staging articles = articles in log |
| Completeness | 1 fact row per distinct PMID; 1 authorship row per signature; bridges complete vs. staging |
| Consistency | PMID unique; `sum(nb_authors)` = authorship rows; every authorship PMID exists in `fact_article` |
| Unknown members | no unknown journal / date / language / author; all 10 `-1` members present |
| Coverage | author country ≥ 95 % (98.2); journal country ≥ 90 % (95.1) |
