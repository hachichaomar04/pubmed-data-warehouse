# Data Model — PubMed Publications Data Warehouse (V1)

> 🇫🇷 Version française : [DATA_MODEL.fr.md](DATA_MODEL.fr.md) · 📊 Interactive diagrams: [diagrams.html](diagrams.html) ·
> 🎤 Oral-defence justification (FR): [Justification_Architecture_DWH_PubMed.pdf](Justification_Architecture_DWH_PubMed.pdf)
>
> Methodology: **Kimball dimensional modelling** (fact constellation, conformed dimensions, targeted snowflake,
> role-playing views, surrogate keys, bridge tables for many-to-many relationships).
> Inputs: findings of the [Data Profiling Report](../profiling/DATA_PROFILING.md) (referenced as Q1…Q15).

## 1. Business questions → model

| Axis | Example questions | Served by |
|---|---|---|
| **Volume & trends** | Publications per year / quarter, per journal, per language, per publication type; share of clinical trials; share of funded research | `fact_article` × `dim_date`, `dim_journal`, `dim_language`, `bridge_article_publication_type` |
| **Authors & institutions** | Most productive authors, institutions and countries; first-author vs. last-author countries; average team size | `fact_authorship` × `dim_author`, `dim_affiliation` → `dim_country` |
| **Collaborations** | Co-author pairs; international vs. domestic articles; strongest country pairs | `fact_authorship` (self-join on `pmid`) + `fact_article.is_international` |
| **MeSH topics** | Top topics, major vs. minor topics, emerging topics per year | `bridge_article_mesh` × `dim_mesh`, `dim_date`; `bridge_article_keyword` as complement (Q13) |

## 2. Layered architecture

| Schema | Role | Content |
|---|---|---|
| `staging` | Raw landing, 1 table per XML entity, text types, no business rules | `stg_article`, `stg_author`, `stg_mesh_heading`, `stg_keyword`, `stg_publication_type`, `stg_language` |
| `core` | Cleaned, typed, deduplicated, normalised entities (3NF) | `article`, `author`, `affiliation`, `article_author`, `article_mesh`, … |
| `mart` | Dimensional model + role-playing views exposed to BI | dimensions, facts, bridges, views (§3) |
| `meta` | ETL audit & data-quality log | `etl_run`, `etl_file_log`, `dq_check_result` |
| `ref` | Static reference data (seeds, versioned in Git) | `country`, `country_alias`, `language`, `publication_type_category` |

Same naming as dbt layers so V2 can migrate the SQL files as dbt models unchanged.

## 3. Dimensional model

The model is **hybrid**:

- **fact constellation**: two fact tables with different grains share conformed dimensions;
- **targeted snowflake**: country is a reference table attached to the journal and to the affiliation;
- **role-playing views**: `dim_date` and `dim_country` are exposed under several business names;
- **bridge tables**: repeated XML tags (MeSH, keywords, types) are kept out of the facts.

### 3.1 Overview — what is linked to what

Colours: 🟥 fact tables · 🟩 **shared** dimensions and reference table · 🟦 single-fact dimensions ·
⬜ bridge tables. Green dotted arrows are **snowflake** links.

```mermaid
flowchart LR
    classDef fact fill:#f8d7da,stroke:#b02a37,stroke-width:2px,color:#000
    classDef shared fill:#d1e7dd,stroke:#146c43,stroke-width:2px,color:#000
    classDef own fill:#cfe2ff,stroke:#0a58ca,color:#000
    classDef bridge fill:#f8f9fa,stroke:#6c757d,stroke-dasharray:4 3,color:#000

    FA["fact_article<br/>1 row = 1 article"]:::fact
    FAU["fact_authorship<br/>1 row = 1 author in 1 article<br/>pmid = degenerate dimension"]:::fact

    DATE["dim_date<br/>(2 roles)"]:::shared
    JOUR["dim_journal"]:::shared
    COUN["dim_country<br/>(2 roles)"]:::shared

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

    DATE -- "pub_date_key + created_date_key" --> FA
    DATE -- "pub_date_key" --> FAU
    JOUR -- "journal_key" --> FA
    JOUR -- "journal_key" --> FAU
    COUN -. "snowflake: journal country" .-> JOUR
    COUN -. "snowflake: author country" .-> AFF

    LANG -- "language_key" --> FA
    STAT -- "status_key" --> FA
    AUTH -- "author_key" --> FAU
    AFF -- "affiliation_key" --> FAU

    FA --- BM --- MESH
    FA --- BK --- KW
    FA --- BP --- PT

    FA x-- "no direct link between facts" --x FAU

    linkStyle 4,5 stroke:#146c43,stroke-width:1.5px
    linkStyle 16 stroke:#b02a37,stroke-width:2px,stroke-dasharray:6 4
```

### 3.2 Bus matrix

The Kimball bus matrix shows **which dimension is used by which fact**. A dimension ticked for both facts
is a **conformed dimension**: defined once and used identically by both facts, so their metrics can be
compared and combined.

| Dimension | `fact_article` | `fact_authorship` | Status |
|---|:---:|:---:|---|
| `dim_date` | ✅ ×2 (publication, creation) | ✅ (publication) | **Shared** + role-playing |
| `dim_journal` | ✅ | ✅ | **Shared** |
| `dim_country` | ◐ via `dim_journal` (journal country) | ◐ via `dim_affiliation` (author country) | **Snowflaked reference**, two roles |
| `dim_language` | ✅ | — | `fact_article` only |
| `dim_article_status` | ✅ | — | `fact_article` only |
| `dim_mesh` | ✅ via `bridge_article_mesh` | — | `fact_article` only |
| `dim_keyword` | ✅ via `bridge_article_keyword` | — | `fact_article` only |
| `dim_publication_type` | ✅ via `bridge_article_publication_type` | — | `fact_article` only |
| `dim_author` | — | ✅ | `fact_authorship` only |
| `dim_affiliation` | — | ✅ | `fact_authorship` only |

### 3.3 Kinds of links in the model

| # | Link type | Where | What it enables |
|---|---|---|---|
| 1 | **Conformed (shared) dimension** | `dim_date` and `dim_journal` linked to **both** facts | Side-by-side metrics from both facts under the same filters, e.g. for *European Urology* in 2015: number of articles (`fact_article`) **and** distinct authors (`fact_authorship`) |
| 2 | **Role-playing dimension** | `dim_date` linked twice to `fact_article` (`pub_date_key`, `created_date_key`); `dim_country` used as "journal country" and "author country" | One physical table per dimension, exposed through **one view per role** (§3.4): no duplication, no ambiguity |
| 3 | **Targeted snowflake** (*outrigger*) | `dim_journal` → `dim_country` and `dim_affiliation` → `dim_country` | Follows the natural hierarchy (journal → country, affiliation → country) and fixes the 659 raw country variants in one place |
| 4 | **Degenerate dimension** + *drill-across* | `pmid` stored in both facts, **with no relationship between them** | Groups the signatures of one article (co-authors, team size). To combine both facts, each one is aggregated separately on a conformed dimension, then results are merged (no fact-to-fact join) |
| 5 | **Bridge table** | `bridge_article_mesh`, `bridge_article_keyword`, `bridge_article_publication_type` | Many-to-many relationships without duplicating `fact_article` rows |

> **Why no direct link between `fact_article` and `fact_authorship`?**
> The two facts have different grains. Joining them duplicates each article once per author (*fan trap*);
> adding a bridge table then yields a Cartesian product (6 authors × 10 MeSH = 60 rows for one article).
> Kimball's *drill-across* is used instead:
>
> ```sql
> WITH articles AS (SELECT journal_key, COUNT(*) AS nb_articles
>                   FROM mart.fact_article GROUP BY journal_key),
>      authors  AS (SELECT journal_key, COUNT(DISTINCT author_key) AS nb_authors
>                   FROM mart.fact_authorship GROUP BY journal_key)
> SELECT j.title, ar.nb_articles, au.nb_authors
> FROM mart.dim_journal j
> JOIN articles ar USING (journal_key)
> LEFT JOIN authors au USING (journal_key);
> ```
>
> **Why are `journal_key` and `pub_date_key` copied into `fact_authorship`?** So that `dim_journal` and `dim_date`
> are directly shared by both facts — which is what makes drill-across possible without going through
> `fact_article` (controlled denormalisation recommended by Kimball).

### 3.4 Role-playing views (semantic layer)

`dim_date` and `dim_country` can each be reached through **two paths**. In a BI tool (Power BI, Tableau,
Metabase…) these loops make filters ambiguous: does "country = France" apply to the journal or to the author?
Each role is therefore exposed as **its own SQL view** with renamed columns. Each path points to its own view,
the relationship graph becomes a tree, with no extra storage and no extra ETL work.

| View | Source table | Role | Linked to |
|---|---|---|---|
| `mart.vue_date_publication` | `dim_date` | Publication date | `fact_article.pub_date_key`, `fact_authorship.pub_date_key` |
| `mart.vue_date_creation` | `dim_date` | Date the record entered PubMed | `fact_article.created_date_key` |
| `mart.vue_country_journal` | `dim_country` | Journal's country of publication | `dim_journal.country_key` |
| `mart.vue_country_author` | `dim_country` | Country of the author's institution | `dim_affiliation.country_key` |

```sql
CREATE VIEW mart.vue_country_author AS
SELECT country_key  AS author_country_key,
       country_name AS author_country,
       continent    AS author_continent
FROM   mart.dim_country;
-- same pattern for vue_country_journal, vue_date_publication, vue_date_creation
```

### 3.5 Full diagram with all attributes

`PK` = primary key · `FK` = foreign key · `UK` = unique natural key.

```mermaid
erDiagram
    dim_date ||--o{ fact_article : "pub_date_key"
    dim_date ||--o{ fact_article : "created_date_key"
    dim_journal ||--o{ fact_article : "journal_key"
    dim_language ||--o{ fact_article : "language_key"
    dim_article_status ||--o{ fact_article : "status_key"

    dim_date ||--o{ fact_authorship : "pub_date_key"
    dim_journal ||--o{ fact_authorship : "journal_key"
    dim_author ||--o{ fact_authorship : "author_key"
    dim_affiliation ||--o{ fact_authorship : "affiliation_key"

    dim_country ||--o{ dim_journal : "country_key (journal country)"
    dim_country ||--o{ dim_affiliation : "country_key (author country)"

    fact_article ||--o{ bridge_article_mesh : "article_key"
    dim_mesh ||--o{ bridge_article_mesh : "mesh_key"
    fact_article ||--o{ bridge_article_keyword : "article_key"
    dim_keyword ||--o{ bridge_article_keyword : "keyword_key"
    fact_article ||--o{ bridge_article_publication_type : "article_key"
    dim_publication_type ||--o{ bridge_article_publication_type : "publication_type_key"

    fact_article {
        int article_key PK
        bigint pmid UK "degenerate dimension"
        int pub_date_key FK
        int created_date_key FK
        int journal_key FK
        int language_key FK
        int status_key FK
        text title
        text doi
        boolean has_abstract
        int abstract_length
        smallint nb_authors
        smallint nb_affiliated_authors
        smallint nb_countries
        smallint nb_mesh
        smallint nb_major_mesh
        smallint nb_keywords
        boolean has_mesh
        boolean is_international
        text source_file
    }
    fact_authorship {
        bigint pmid PK "degenerate dimension"
        smallint author_position PK
        int author_key FK
        int affiliation_key FK
        int journal_key FK
        int pub_date_key FK
        boolean is_first_author
        boolean is_last_author
    }
    dim_date {
        int date_key PK "YYYYMM, MM=00 if month unknown"
        smallint year
        smallint month
        text month_name
        smallint quarter
        smallint semester
        boolean is_month_known
    }
    dim_journal {
        int journal_key PK
        text nlm_unique_id UK
        text title
        text iso_abbreviation
        text medline_ta
        text issn_print
        text issn_electronic
        text issn_linking
        int country_key FK "journal country"
    }
    dim_affiliation {
        int affiliation_key PK
        text affiliation_hash UK
        text affiliation_clean
        text institution_name
        text city
        int country_key FK "author country"
    }
    dim_country {
        int country_key PK
        char iso2 UK
        char iso3
        text country_name
        text continent
    }
    dim_author {
        int author_key PK
        text author_nk UK "normalised last|fore name"
        text last_name
        text fore_name
        text initials
        text orcid
        boolean is_collective
    }
    dim_language {
        int language_key PK
        char code UK "ISO 639-2"
        text language_name
    }
    dim_article_status {
        int status_key PK
        text medline_status
        text publication_status
        text pub_model
        text date_precision
    }
    dim_mesh {
        int mesh_key PK
        text descriptor_ui UK
        text descriptor_name
    }
    dim_keyword {
        int keyword_key PK
        text keyword_norm UK
        text keyword_display
    }
    dim_publication_type {
        int publication_type_key PK
        text type_name UK
        text ui
        text category
        boolean is_funding_type
    }
    bridge_article_mesh {
        int article_key PK,FK
        int mesh_key PK,FK
        boolean is_major_topic
        smallint nb_qualifiers
    }
    bridge_article_keyword {
        int article_key PK,FK
        int keyword_key PK,FK
    }
    bridge_article_publication_type {
        int article_key PK,FK
        int publication_type_key PK,FK
    }
```

## 4. Fact tables

### `mart.fact_article` — grain: **one row per distinct article (PMID)**

| Column | Type | Source / rule |
|---|---|---|
| `article_key` | int PK | surrogate |
| `pmid` | bigint UK | `MedlineCitation/PMID` — degenerate dimension, dedup key (Q1) |
| `pub_date_key` | int FK | `JournalIssue/PubDate` → YYYYMM (Q3, Q4) |
| `created_date_key` | int FK | `DateCreated` (second role of `dim_date`) |
| `journal_key` | int FK | `MedlineJournalInfo/NlmUniqueID` (Q7) |
| `language_key` | int FK | first `Language` (Q5) — 29 bilingual articles keep their primary language |
| `status_key` | int FK | junk dimension (statuses + date precision) |
| `title` | text | `ArticleTitle` (full text incl. inline tags) |
| `doi` | text | `ArticleId[@IdType=doi]`, `DOI:` prefix stripped (Q14) |
| `has_abstract` | boolean | Q15 |
| `abstract_length` | int | chars, all sections concatenated |
| `nb_authors` | smallint | person + collective authors |
| `nb_affiliated_authors` | smallint | authors with ≥1 affiliation |
| `nb_countries` | smallint | distinct countries of the authors' affiliations (known only), computed during ETL |
| `nb_mesh` / `nb_major_mesh` | smallint | Q13 |
| `nb_keywords` | smallint | |
| `has_mesh` | boolean | filter for topic analysis (Q13) |
| `is_international` | boolean | `nb_countries ≥ 2` |
| `source_file` | text | lineage to XML file |

Count measures are **additive** across all dimensions. `is_international` is a flag,
aggregated with `COUNT(*) FILTER (WHERE is_international)`.

### `mart.fact_authorship` — grain: **one row per author position in an article**

Factless fact table (event = "author X signed article Y at position N"), analysed by **counting** rows
(signatures, distinct authors, countries…).

| Column | Rule |
|---|---|
| `pmid`, `author_position` | PK; `pmid` = **degenerate dimension** (no relationship to `fact_article`); position = order in `AuthorList` (1-based) |
| `author_key` | `dim_author` (Q9, Q10) |
| `affiliation_key` | **first** affiliation of the author; `-1` if none (Q11). The author's country is reached via `dim_affiliation.country_key` |
| `journal_key` | copied from the article (shared dimension, §3.3) |
| `pub_date_key` | copied from the article (shared dimension, §3.3) |
| `is_first_author`, `is_last_author` | position = 1 / position = max |

Co-authorship pairs = self-join on `pmid` with `a.author_key < b.author_key`.

### Bridge tables (article ↔ multi-valued attributes)

| Table | Grain | Extra columns |
|---|---|---|
| `bridge_article_mesh` | article × MeSH descriptor | `is_major_topic` (descriptor **or** any qualifier `MajorTopicYN=Y`), `nb_qualifiers` |
| `bridge_article_keyword` | article × normalised keyword | — |
| `bridge_article_publication_type` | article × publication type | — |

> ⚠️ **Querying through a bridge table**: each article appears once per linked value
> (35,778 article × MeSH rows for 2,608 indexed articles in the well-formed files). Count articles with
> `COUNT(DISTINCT article_key)`; to sum an article measure filtered on a MeSH term, filter with `EXISTS`
> rather than a join.

## 5. Dimensions

| Dimension | Natural key | Key attributes | Rules / notes |
|---|---|---|---|
| `dim_date` | `YYYYMM` | year, month, month_name, quarter, semester, `is_month_known` | Month grain; one *year-only* member per year (`MM = 00`). `MedlineDate` (`2015 Jul-Aug`) → first month; `Season` → first month of season (Q3). Exposed through `vue_date_publication` and `vue_date_creation` |
| `dim_journal` | `nlm_unique_id` | title, iso_abbreviation, medline_ta, issn_print, issn_electronic, issn_linking, country_key | Canonical title = most frequent variant (Q7). SCD type 1 (static source) |
| `dim_affiliation` | md5 of cleaned text | affiliation_clean, institution_name, city, **country_key** | E-mails and "Electronic address:" removed; institution extracted heuristically (see L3); country extracted from the affiliation text (snowflake to `dim_country`). Member `-1` = "Unknown", country `-1` (Q11) |
| `dim_country` | ISO 3166 alpha-2 | country_name, iso3, continent | Snowflaked shared reference: journal country (via `dim_journal`) and author country (via `dim_affiliation`). Built from `ref.country` + `ref.country_alias` (US states, `P.R. China`, `España`, `Korea`…) (Q8, Q12). Exposed through `vue_country_journal` and `vue_country_author` |
| `dim_author` | `author_nk` = `lower(unaccent(last_name))‖'|'‖lower(unaccent(fore_name))` | last_name, fore_name, initials, orcid, is_collective | See limitation L1 (§7). Collective names keyed on `group:<name>` (Q10). Kept separate from `dim_affiliation` because a researcher changes institution over time |
| `dim_language` | ISO 639-2 code (lower) | language_name | Q5 |
| `dim_article_status` | combination | medline_status, publication_status, pub_model, date_precision (`day`/`month`/`season`/`year`) | Kimball *junk dimension* (low-cardinality flags) |
| `dim_mesh` | `descriptor_ui` | descriptor_name | See limitation L4 |
| `dim_keyword` | `keyword_norm` (lower, trimmed, collapsed spaces) | keyword_display | 7,174 raw → 6,444 normalised values |
| `dim_publication_type` | normalised `type_name` | ui, category, is_funding_type | Publisher records have no UI → UI filled by name lookup (Q6). Categories below |

**Unknown members**: every dimension has a row with key **`-1`** (`Unknown`) so that
no foreign key is ever NULL.

**Publication type categories** (`ref.publication_type_category`):

| Category | Types |
|---|---|
| Primary research | Journal Article, Comparative Study, Multicenter Study, Observational Study, Evaluation Studies, Validation Studies, Case Reports, Technical Report |
| Clinical trial | Clinical Trial (+ Phase I/II/III), Randomized Controlled Trial, Controlled Clinical Trial, Clinical Study |
| Review & synthesis | Review, Meta-Analysis, Practice Guideline, Consensus Development Conference |
| Funding (flag) | Research Support, * (6 variants) → `is_funding_type = true` |
| Opinion & news | Comment, Editorial, Letter, Interview, News, Autobiography, Historical Article |
| Other | English Abstract, Video-Audio Media, Congresses, Published Erratum |

## 6. ETL audit (`meta` schema)

| Table | Grain | Purpose |
|---|---|---|
| `etl_run` | 1 row per run | start/end, status, row counts per layer |
| `etl_file_log` | 1 row per file per run | `status` (`valid` / `repaired` / `quarantined`), `repair_rules`, `nb_articles`, `error` |
| `dq_check_result` | 1 row per check per run | check name, expected, actual, passed |

Reconciliation targets for the current dataset (from profiling):
`4,036 files = 3,883 valid + 103 repaired + 50 quarantined` → **3,984 articles** in `fact_article`.

## 7. Known limitations of V1 (explained)

Each limitation follows the same pattern: **the problem**, **a real example from the data**,
**the impact on analyses**, **what V1 does**, and **the V2 fix**.

### L1 — Authors cannot be identified with certainty

- **Problem**: PubMed has no unique author identifier. ORCID (a researcher ID) is filled for only
  0.2 % of authors, so name and first name are the only way to recognise a person.
- **Real examples**:
  - *Homonyms*: "Wang Y" appears 44 times. It may hide *Wang Yan*, *Wang Ying*, *Wang Yi*… and
    different people can share exactly the same name (e.g. two researchers named *Wang Yan* in two universities).
  - *Same person, different places*: *Firas Abdollah* appears with affiliations in Italy and in the USA
    because he moved; here the name key correctly recognises him.
- **Impact**: two homonyms are counted as **one person**, inflating their output. The "most productive
  authors" ranking can be biased for very common names (Wang, Li, Zhang…).
- **V1**: author key = full last name + first name, unaccented and lower-cased. More precise than
  last name + initial (*Wang Yan* and *Wang Ying* are already separated), but true homonyms stay merged.
- **V2**: disambiguation — two "Wang Yan" signatures are the same person only if they share co-authors
  or a similar affiliation.

### L2 — Only one affiliation kept per author

- **Problem**: an author may list several institutions in the same article (about 900 authors list 2 to 6).
  V1 keeps only the **first** one.
- **Real example**: *Andreas Stang* lists, in one article:
  1. University Hospital of Essen, **Germany**;
  2. Boston University, **USA**;
  3. German Consortium of Translational Cancer Research, **Germany**.

  V1 keeps Germany only.
- **Impact**: his contribution is not counted for the USA or Boston University; the Germany–USA
  collaboration of that article may be missed.
- **Scale**: small — about 6 % of affiliated authors (935 of 15,520) have several affiliations.
- **V2**: bridge author ↔ affiliations to keep all of them.

### L3 — Institution names are extracted by an approximate rule

- **Problem**: an affiliation is free text ("Department of Urology, University of Texas, Dallas, TX, USA."),
  not structured fields. V1 picks the segment containing a keyword such as *University*, *Hospital*,
  *Institute*, *Center*…
- **Real examples where the rule fails**:
  - "Universidad del Norte, Asunción, Paraguay" — Spanish, not English;
  - "International Agency for Research on Cancer, Lyon, France" — *Agency* is not in the list;
  - "CPO Piemonte, AOU Città della Salute…" — Italian acronyms.
- **Impact**: some institutions are missed or badly named. The institution ranking is **indicative**,
  whereas the **country** ranking is reliable thanks to the country mapping table.
- **V2**: matching against ROR (*Research Organization Registry*), a free worldwide registry giving each
  institution a unique ID and its name variants in several languages.

### L4 — MeSH topics are not grouped into families

- **Problem**: MeSH is a **hierarchical** vocabulary (a tree). For instance *Prostatic Neoplasms* and
  *Kidney Neoplasms* are branches of *Urogenital Neoplasms*, itself under *Neoplasms*. The XML files
  contain the descriptor **but not its position in the tree**.
- **Impact**: articles on *Prostatic Neoplasms* can be counted, but "how many articles are about urologic
  cancers in general?" cannot be answered directly without listing every descriptor by hand.
- **V2**: load the official MeSH tree file (free from the NLM) to roll topics up and down in dashboards.

### L5 — Funding is not modelled

- **Problem**: 23 % of articles list their grants (agency and country), e.g. "National Cancer Institute,
  United States". V1 does not use this information.
- **Still possible in V1**: the *Research Support, …* publication types already tell **whether** an article
  is funded and by which broad kind of funder (NIH, US government, non-US) — flag `is_funding_type`.
- **Impact**: "which agency funds the most research?" cannot be answered.
- **V2**: `dim_funding_agency` + `bridge_article_grant`.

### L6 — Everything is reloaded on each run

- **Problem**: each ETL run empties the tables and reloads all 4,036 files (full load).
- **Impact today**: none — the load takes seconds. It would not scale to millions of articles or daily updates.
- **V2**: incremental load — only new PMIDs or articles with a more recent `DateRevised`.

### Summary

| # | Limitation | Analyses affected | Severity in V1 | V2 fix |
|---|---|---|---|---|
| L1 | Author homonyms merged | Author ranking | Medium (common names) | Disambiguation |
| L2 | One affiliation per author | Countries, institutions, collaborations | Low (~6 % of affiliated authors) | Author ↔ affiliation bridge |
| L3 | Heuristic institution extraction | Institution ranking | Medium | ROR registry |
| L4 | MeSH without hierarchy | Topic roll-up | Low (detail stays exact) | MeSH tree |
| L5 | Funding not modelled | Funder analysis | Low (outside the 4 axes) | Funding agency dimension |
| L6 | Full reload | Performance, not results | None today | Incremental load |

## 8. Model change log

| Version | Change | Reason |
|---|---|---|
| 1.0 → 1.1 | `journal_key` added to `fact_authorship` | Make `dim_journal` shared by both facts (drill-across) |
| 1.1 → 1.2 | Link `fact_authorship.article_key → fact_article` removed; `pmid` kept as degenerate dimension | Avoid fan trap and Cartesian product between facts of different grains |
| 1.1 → 1.2 | `country_key` moved from `fact_authorship` to `dim_affiliation` (snowflake) | Follow the PubMed hierarchy Author → Affiliation → Country |
| 1.1 → 1.2 | Role-playing views on `dim_date` and `dim_country` | Remove loops and ambiguous filters in the BI tool |

Detailed justification (French): [Justification_Architecture_DWH_PubMed.pdf](Justification_Architecture_DWH_PubMed.pdf).
