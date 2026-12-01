# PubMed Data Warehouse

**From 4,036 raw (and partly broken) PubMed XML files to a tested dimensional data warehouse in PostgreSQL and a Power BI dashboard.**

Python ETL · PostgreSQL 18 · Kimball star schema (fact constellation) · 18 automated data-quality checks · 29 tests · Power BI

> 🇫🇷 Documentation also available in French: [data model](docs/model/DATA_MODEL.fr.md) ·
> [verification guide](docs/etl/VERIFICATION.fr.md) · [Power BI guide](powerbi/GUIDE_POWERBI.fr.md) ·
> [architecture rationale (PDF)](docs/model/Justification_Architecture_DWH_PubMed.pdf)

---

## At a glance

| | |
|---|---|
| Source | 4,036 PubMed XML files (63 MB), corpus focused on prostate cancer research, 2012–2016 |
| Data repaired | 103 files with malformed XML fixed by 5 repair rules, 50 unrecoverable files quarantined and logged |
| Warehouse | **3,984 articles · 29,438 author signatures · 23,365 authors · 1,073 journals · 3,945 MeSH topics** |
| Model | 2 facts, 10 dimensions, 3 bridge tables, 4 role-playing views |
| Quality | 18 data-quality checks stored on every run, all passing; 98.2 % of affiliations geocoded to a country |
| Run time | full reload in one transaction, about 30 s to 2.5 min depending on disk cache |

## Architecture

```mermaid
flowchart LR
    X[("4,036 XML files")] --> R["xml_repair.py<br/>decode · repair · quarantine"]
    R --> S["staging<br/>raw rows, COPY"]
    S --> C["core<br/>clean, typed, deduplicated<br/>affiliation parsing"]
    C --> M["mart (gold)<br/>star schema"]
    M --> BI["Power BI<br/>5-page dashboard"]
    REF["ref<br/>seeds: countries, aliases,<br/>languages, publication types"] --> C
    R -. "1 row per file" .-> META["meta<br/>run log · file log ·<br/>DQ results"]
    M -. "18 checks" .-> META
```

| Layer | Schema | Built by | Content |
|---|---|---|---|
| Bronze | `staging` | [extract.py](src/pubmed_dwh/extract.py) | 6 tables, one row per XML element, loaded with PostgreSQL `COPY` |
| Silver | `core` | [sql/transform/2*](sql/transform/) | deduplicated articles, partial dates typed with their precision, author natural keys, affiliations parsed into institution / city / country |
| Gold | `mart` | [sql/transform/3*](sql/transform/) | dimensional model, full reload, `-1` "Unknown" member in every dimension |
| Audit | `meta` | [pipeline.py](src/pubmed_dwh/pipeline.py), [quality.py](src/pubmed_dwh/quality.py) | run history, per-file load log with repair rules, data-quality results |
| Reference | `ref` | [seeds/](seeds/) | 249 ISO countries, ~240 country aliases, 48 languages, 39 publication types |

The whole run (extract → transform → checks) is **one database transaction**: a failure leaves the warehouse unchanged.
Table and folder names follow dbt conventions so that V2 can move the SQL into dbt models without renaming.

## Data model

```mermaid
flowchart LR
    classDef fact fill:#f8d7da,stroke:#b02a37,stroke-width:2px,color:#000
    classDef shared fill:#d1e7dd,stroke:#146c43,stroke-width:2px,color:#000
    classDef own fill:#cfe2ff,stroke:#0a58ca,color:#000
    classDef bridge fill:#f8f9fa,stroke:#6c757d,stroke-dasharray:4 3,color:#000

    FA["fact_article<br/>1 row = 1 article"]:::fact
    FAU["fact_authorship<br/>1 row = 1 author in 1 article"]:::fact
    DATE["dim_date (2 roles)"]:::shared
    JOUR["dim_journal"]:::shared
    COUN["dim_country (2 roles)"]:::shared
    LANG["dim_language"]:::own
    STAT["dim_article_status"]:::own
    AUTH["dim_author"]:::own
    AFF["dim_affiliation"]:::own
    MESH["dim_mesh"]:::own
    KW["dim_keyword"]:::own
    PT["dim_publication_type"]:::own
    BM["bridge_article_mesh"]:::bridge
    BK["bridge_article_keyword"]:::bridge
    BP["bridge_article_publication_type"]:::bridge

    DATE --> FA
    DATE --> FAU
    JOUR --> FA
    JOUR --> FAU
    COUN -. "journal country" .-> JOUR
    COUN -. "author country" .-> AFF
    LANG --> FA
    STAT --> FA
    AUTH --> FAU
    AFF --> FAU
    FA --- BM --- MESH
    FA --- BK --- KW
    FA --- BP --- PT
```

Design choices (each one is argued in [DATA_MODEL.md](docs/model/DATA_MODEL.md) and the
[architecture rationale](docs/model/Justification_Architecture_DWH_PubMed.pdf)):

- **Fact constellation** with two grains: the article, and the author signature. `dim_date` and `dim_journal` are **conformed** (shared by both facts).
- **No link between the two facts.** `pmid` is a degenerate dimension in `fact_authorship`; the facts are combined by **drill-across** (aggregate each, then join on a shared key), which avoids fan traps.
- **Targeted snowflake**: `dim_country` sits under `dim_journal` and `dim_affiliation`, and is exposed through **role-playing views** (`vue_country_journal`, `vue_country_author`, plus two date roles) so BI tools never see an ambiguous filter path.
- **Bridge tables** for the many-to-many tags (MeSH, keywords, publication types). Counting through a bridge needs `COUNT(DISTINCT)`: on this data, a naive join returns 36,238 rows for 2,642 articles.
- **Junk dimension** `dim_article_status` for low-cardinality flags, including the precision of the publication date (day / month / season / year).

Full column-level diagram: open [docs/model/diagrams.html](docs/model/diagrams.html) through a local web server (see [DATA_MODEL.md](docs/model/DATA_MODEL.md)).

## Data engineering highlights

**Profiling before modelling.** [profile_xml.py](profiling/profile_xml.py) inventoried every XML path and its fill rate
([DATA_PROFILING.md](docs/profiling/DATA_PROFILING.md)) before any table was designed.

**Repairing the source instead of dropping it.** 153 files were not valid XML. Each defect was diagnosed
([invalid_files.csv](docs/profiling/invalid_files.csv)) and handled by a tested rule in [xml_repair.py](src/pubmed_dwh/xml_repair.py):
byte-order mark, missing `<` on the root, closing root tag misplaced between articles, unescaped `<` in text, broken tail.
103 files are fully recovered; 50 truncated files are quarantined. Every file gets a row in `meta.etl_file_log`
with its status and the rules applied, so nothing is lost silently.

**Geocoding free-text affiliations.** Affiliations such as
`Department of Oral and Maxillofacial Surgery, University of Mainz, Augustusplatz 2, 55131, Mainz, Germany`
(→ institution *University of Mainz*, city *Mainz*, country *Germany*) are split, normalised
(`unaccent`, lower case) and matched against ISO names plus ~240 curated aliases (US states, `P.R. China`, `España`, `Turkey`…).
Result: **98.2 %** of signatures with an affiliation get a country; institution and city are found for ~94 %.

**Data-quality checks as part of the pipeline** ([quality.py](src/pubmed_dwh/quality.py)):

| Group | Examples |
|---|---|
| Reconciliation | every file logged; valid + repaired + quarantined = files; staging articles = articles in the file log |
| Completeness | one fact row per distinct PMID; one authorship row per signature; bridges complete |
| Consistency | PMID unique; `sum(nb_authors)` = authorship rows; every authorship PMID exists in `fact_article` |
| Unknown members | no unknown journal / date / language / author; all ten `-1` members present |
| Coverage thresholds | author country ≥ 95 % (98.2); journal country ≥ 90 % (95.1) |

**Tests.** [test_xml_repair.py](tests/test_xml_repair.py) covers the repair rules; [test_mart.py](tests/test_mart.py)
checks the gold layer structure (keys, grain, no fact-to-fact foreign key, snowflake links, unknown members, business rules).
A manual audit script, [verify_gold.sql](sql/checks/verify_gold.sql), follows one article from XML to the star.

**Performance.** Measures are computed set-based (aggregated CTEs instead of correlated subqueries): the fact load went from 135 s to 11 s.

## Findings

Reference queries: [sql/analysis/](sql/analysis/), one file per axis.

| Axis | Result |
|---|---|
| Volume | 3,984 articles in 1,073 journals; *PLoS One* leads (157), then *The Prostate* (94) and *Oncotarget* (80) |
| Countries | authors from the United States sign 1,399 articles, then China (359), Italy and the United Kingdom (245 each) |
| Collaboration | 7.4 authors per article on average, rising from 7.0 (2013) to 7.8 (2016); Switzerland (57 %) and Belgium (55 %) have the highest share of international articles |
| Topics | *Prostatic Neoplasms* is a major topic of 1,746 articles; most frequent pairing: *Prostatectomy* (161 articles) |

Read with care: 46 % of signatures carry no affiliation, and before 2014 PubMed usually recorded the first author's affiliation
only. The jump of international articles from 0.2 % (2013) to 24.6 % (2016) is mostly a **collection artefact**, not a trend.

## Dashboard

Power BI Desktop, import mode on the `mart` schema, 5 pages: overview, authors & institutions, collaborations, MeSH topics,
data quality. The semantic model reuses the warehouse as is (17 relationships, bidirectional only on the bridges)
and combines the two facts with `TREATAS` on the PMID. Build steps, DAX measures and expected values:
[GUIDE_POWERBI.fr.md](powerbi/GUIDE_POWERBI.fr.md) · [measures.dax](powerbi/measures.dax).

<!-- Add the screenshots exported from Power BI, then remove this comment:
![Overview](docs/img/dashboard_overview.png)
![Data quality](docs/img/dashboard_quality.png)
![Semantic model](docs/img/powerbi_model.png)
-->

## Run it

Requirements: Python ≥ 3.12, PostgreSQL ≥ 15 running locally.

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env                 # then choose a password for DWH_PASSWORD
python -m pubmed_dwh.bootstrap         # once: role, database, unaccent extension (asks the postgres password)
python -m pubmed_dwh.init_db           # creates all schemas, tables and views (idempotent)
python -m pubmed_dwh.pipeline          # extract -> transform -> 18 checks
pytest -v
```

The full course dataset is not published. A **100-file sample** ([data/sample/](data/sample/)) with valid, repaired and
quarantined files is included: set `DATA_DIR=data/sample` in `.env` to run on it. On the sample, 17 of the 18 checks pass:
journal-country coverage reaches 87.8 % against a threshold of 90 % calibrated on the full corpus, so the run is reported as
failed. This is the intended behaviour: the thresholds are real gates, not decoration.

More: [ETL_PIPELINE.md](docs/etl/ETL_PIPELINE.md) (steps, country detection, check list).

## Repository layout

```text
src/pubmed_dwh/      Python package: config, XML repair, extract, transform runner, checks, pipeline
sql/ddl/             schemas, tables, constraints, role views, audit views
sql/transform/       core (2*) and mart (3*) transformations, run in order
sql/analysis/        reference analytical queries (4 axes)
sql/checks/          manual audit of the gold layer
seeds/               reference CSVs (countries, aliases, languages, publication types)
tests/               pytest: repair rules + gold layer structure
profiling/           source profiling scripts
docs/                profiling report, data model (EN/FR), ETL and verification guides, rationale PDF
powerbi/             Power BI guide, DAX measures, theme
scripts/             seed and sample generators, PDF builder
data/sample/         100 source XML files
```

## Known limitations

Documented with real examples in [DATA_MODEL.md §7](docs/model/DATA_MODEL.md):
author identity relies on names (homonyms such as *Wang Y* are merged), only the first affiliation of an author is kept,
institution and city are heuristic, and the model is a full reload (no history of changes).

## Roadmap (V2)

- Transformations as **dbt** models with tests and lineage docs
- **Airflow** orchestration and incremental loads (SCD type 2 on journals and affiliations)
- **Docker Compose** for PostgreSQL + pipeline, **GitHub Actions** CI running the tests on the sample
- ORCID-based author disambiguation, all affiliations per author (bridge)

## Author & license

Omar Hachicha — course project, Data Warehouse & BI module (2026).
Code released under the [MIT License](LICENSE). The PubMed records in `data/sample/` come from the U.S. National Library of Medicine (PubMed) and are included only as a small test sample.
