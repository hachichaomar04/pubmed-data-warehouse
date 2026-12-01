# Modèle de données — Entrepôt de données des publications PubMed (V1)

> 🇬🇧 English version: [DATA_MODEL.md](DATA_MODEL.md) · 📊 Diagrammes interactifs : [diagrams.html](diagrams.html) ·
> 🎤 Justification pour la soutenance : [Justification_Architecture_DWH_PubMed.pdf](Justification_Architecture_DWH_PubMed.pdf)
>
> Méthodologie : **modélisation dimensionnelle de Kimball** (constellation de faits, dimensions conformes,
> flocon ciblé, vues de rôle, clés de substitution, tables de liaison pour les relations plusieurs-à-plusieurs).
> Entrées : constats du [rapport de profilage des données](../profiling/DATA_PROFILING.md) (référencés Q1…Q15).

## 1. Questions métier → modèle

| Axe | Exemples de questions | Tables utilisées |
|---|---|---|
| **Volumétrie et tendances** | Publications par année / trimestre, par revue, par langue, par type de publication ; part des essais cliniques ; part des travaux financés | `fact_article` × `dim_date`, `dim_journal`, `dim_language`, `bridge_article_publication_type` |
| **Auteurs et institutions** | Auteurs, institutions et pays les plus productifs ; pays du premier auteur vs du dernier auteur ; taille moyenne des équipes | `fact_authorship` × `dim_author`, `dim_affiliation` → `dim_country` |
| **Collaborations** | Paires de co-auteurs ; articles internationaux vs nationaux ; couples de pays qui collaborent le plus | `fact_authorship` (auto-jointure sur `pmid`) + `fact_article.is_international` |
| **Thématiques MeSH** | Sujets dominants, sujets majeurs vs secondaires, sujets émergents par année | `bridge_article_mesh` × `dim_mesh`, `dim_date` ; `bridge_article_keyword` en complément (Q13) |

## 2. Architecture en couches

| Schéma | Rôle | Contenu |
|---|---|---|
| `staging` | Zone d'atterrissage brute : une table par entité XML, colonnes texte, aucune règle métier | `stg_article`, `stg_author`, `stg_mesh_heading`, `stg_keyword`, `stg_publication_type`, `stg_language` |
| `core` | Entités nettoyées, typées, dédoublonnées et normalisées (3FN) | `article`, `author`, `affiliation`, `article_author`, `article_mesh`, … |
| `mart` | Modèle dimensionnel + vues de rôle exposées à l'outil de BI | dimensions, faits, tables de liaison, vues (§3) |
| `meta` | Audit de l'ETL et journal de qualité des données | `etl_run`, `etl_file_log`, `dq_check_result` |
| `ref` | Données de référence statiques (fichiers *seeds* versionnés dans Git) | `country`, `country_alias`, `language`, `publication_type_category` |

Les couches portent les mêmes noms que dans dbt : en V2, les fichiers SQL deviendront des modèles dbt sans modification.

## 3. Schéma dimensionnel

Le modèle est **hybride** :

- **constellation** : deux tables de faits de grains différents partagent des dimensions conformes ;
- **flocon ciblé** : le pays est un référentiel rattaché à la revue et à l'affiliation ;
- **vues de rôle** : `dim_date` et `dim_country` sont exposées sous plusieurs noms métier ;
- **tables de liaison** : les balises XML répétées (MeSH, mots-clés, types) sont isolées hors des faits.

### 3.1 Vue d'ensemble : qui est relié à qui

Couleurs : 🟥 tables de faits · 🟩 dimensions **partagées** et référentiel · 🟦 dimensions propres à un seul fait ·
⬜ tables de liaison. Les flèches en pointillé vert sont les liens en **flocon**.

```mermaid
flowchart LR
    classDef fact fill:#f8d7da,stroke:#b02a37,stroke-width:2px,color:#000
    classDef shared fill:#d1e7dd,stroke:#146c43,stroke-width:2px,color:#000
    classDef own fill:#cfe2ff,stroke:#0a58ca,color:#000
    classDef bridge fill:#f8f9fa,stroke:#6c757d,stroke-dasharray:4 3,color:#000

    FA["fact_article<br/>1 ligne = 1 article"]:::fact
    FAU["fact_authorship<br/>1 ligne = 1 auteur dans 1 article<br/>pmid = dimension dégénérée"]:::fact

    DATE["dim_date<br/>(2 rôles)"]:::shared
    JOUR["dim_journal"]:::shared
    COUN["dim_country<br/>(2 rôles)"]:::shared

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
    COUN -. "flocon : pays de la revue" .-> JOUR
    COUN -. "flocon : pays de l'auteur" .-> AFF

    LANG -- "language_key" --> FA
    STAT -- "status_key" --> FA
    AUTH -- "author_key" --> FAU
    AFF -- "affiliation_key" --> FAU

    FA --- BM --- MESH
    FA --- BK --- KW
    FA --- BP --- PT

    FA x-- "aucun lien direct entre faits" --x FAU

    linkStyle 4,5 stroke:#146c43,stroke-width:1.5px
    linkStyle 16 stroke:#b02a37,stroke-width:2px,stroke-dasharray:6 4
```

### 3.2 Matrice de bus (*bus matrix* de Kimball)

La matrice de bus est l'outil standard de Kimball pour montrer **quelle dimension est utilisée par quel fait**.
Une dimension cochée dans les deux colonnes est une **dimension conforme** : elle est définie une seule fois
et utilisée de la même façon par les deux faits, ce qui permet de les comparer et de les combiner.

| Dimension | `fact_article` | `fact_authorship` | Statut |
|---|:---:|:---:|---|
| `dim_date` | ✅ ×2 (publication, création) | ✅ (publication) | **Partagée** + rôles multiples |
| `dim_journal` | ✅ | ✅ | **Partagée** |
| `dim_country` | ◐ via `dim_journal` (pays de la revue) | ◐ via `dim_affiliation` (pays de l'auteur) | **Référentiel en flocon**, deux rôles |
| `dim_language` | ✅ | — | Propre à `fact_article` |
| `dim_article_status` | ✅ | — | Propre à `fact_article` |
| `dim_mesh` | ✅ via `bridge_article_mesh` | — | Propre à `fact_article` |
| `dim_keyword` | ✅ via `bridge_article_keyword` | — | Propre à `fact_article` |
| `dim_publication_type` | ✅ via `bridge_article_publication_type` | — | Propre à `fact_article` |
| `dim_author` | — | ✅ | Propre à `fact_authorship` |
| `dim_affiliation` | — | ✅ | Propre à `fact_authorship` |

### 3.3 Les types de liaison du modèle

| # | Type de liaison | Où | Ce que cela permet |
|---|---|---|---|
| 1 | **Dimension conforme (partagée)** | `dim_date` et `dim_journal` sont reliées aux **deux** faits | Mettre côte à côte des indicateurs des deux faits avec les mêmes filtres. Ex. : pour la revue *European Urology* en 2015, nombre d'articles (`fact_article`) **et** nombre d'auteurs distincts (`fact_authorship`) |
| 2 | **Dimension à rôles multiples** (*role-playing*) | `dim_date` est reliée deux fois à `fact_article` (`pub_date_key`, `created_date_key`) ; `dim_country` sert de « pays de la revue » et de « pays de l'auteur » | Une seule table physique par dimension, exposée par une **vue par rôle** (§3.4) : pas de duplication, pas d'ambiguïté |
| 3 | **Flocon ciblé** (*outrigger*) | `dim_journal` → `dim_country` et `dim_affiliation` → `dim_country` | Respecter la hiérarchie naturelle (revue → pays, affiliation → pays) et corriger les 659 variantes de pays en un seul endroit |
| 4 | **Dimension dégénérée** + *drill-across* | `pmid` est stocké dans les deux faits, **sans relation entre eux** | Regrouper les signatures d'un même article (co-auteurs, taille d'équipe). Pour combiner les deux faits, on agrège chacun séparément sur une dimension conforme, puis on assemble (pas de jointure fait-fait) |
| 5 | **Table de liaison** (*bridge*) | `bridge_article_mesh`, `bridge_article_keyword`, `bridge_article_publication_type` | Gérer les relations plusieurs-à-plusieurs sans dupliquer les lignes de `fact_article` |

> **Pourquoi pas de lien direct entre `fact_article` et `fact_authorship` ?**
> Les deux faits n'ont pas le même grain. Les joindre duplique chaque article autant de fois qu'il a d'auteurs
> (*effet d'éventail*) ; ajouter une table de liaison donne un produit cartésien
> (6 auteurs × 10 MeSH = 60 lignes pour un seul article). On utilise donc le *drill-across* de Kimball :
>
> ```sql
> WITH articles AS (SELECT journal_key, COUNT(*) AS nb_articles
>                   FROM mart.fact_article GROUP BY journal_key),
>      auteurs  AS (SELECT journal_key, COUNT(DISTINCT author_key) AS nb_auteurs
>                   FROM mart.fact_authorship GROUP BY journal_key)
> SELECT j.title, ar.nb_articles, au.nb_auteurs
> FROM mart.dim_journal j
> JOIN articles ar USING (journal_key)
> LEFT JOIN auteurs au USING (journal_key);
> ```
>
> **Pourquoi `journal_key` et `pub_date_key` sont recopiées dans `fact_authorship` ?** Pour que `dim_journal` et
> `dim_date` soient directement partagées par les deux faits : c'est ce qui rend le *drill-across* possible
> sans passer par `fact_article` (dénormalisation contrôlée recommandée par Kimball).

### 3.4 Vues de rôle (couche sémantique)

`dim_date` et `dim_country` sont chacune atteignables par **deux chemins**. Dans un outil de BI (Power BI, Tableau,
Metabase…), ces boucles rendent les filtres ambigus : un filtre « pays = France » porte-t-il sur la revue ou sur
l'auteur ? On expose donc **une vue SQL par rôle**, avec des colonnes renommées. Chaque chemin pointe vers sa propre
vue, le graphe des relations devient un arbre, sans stockage supplémentaire ni travail ETL en plus.

| Vue | Table source | Rôle | Reliée à |
|---|---|---|---|
| `mart.vue_date_publication` | `dim_date` | Date de publication | `fact_article.pub_date_key`, `fact_authorship.pub_date_key` |
| `mart.vue_date_creation` | `dim_date` | Date d'entrée dans PubMed | `fact_article.created_date_key` |
| `mart.vue_country_journal` | `dim_country` | Pays d'édition de la revue | `dim_journal.country_key` |
| `mart.vue_country_author` | `dim_country` | Pays de l'établissement de l'auteur | `dim_affiliation.country_key` |

```sql
CREATE VIEW mart.vue_country_author AS
SELECT country_key  AS author_country_key,
       country_name AS author_country,
       continent    AS author_continent
FROM   mart.dim_country;
-- même principe pour vue_country_journal, vue_date_publication, vue_date_creation
```

### 3.5 Schéma complet avec tous les attributs

`PK` = clé primaire · `FK` = clé étrangère · `UK` = clé naturelle unique.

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

    dim_country ||--o{ dim_journal : "country_key (pays revue)"
    dim_country ||--o{ dim_affiliation : "country_key (pays auteur)"

    fact_article ||--o{ bridge_article_mesh : "article_key"
    dim_mesh ||--o{ bridge_article_mesh : "mesh_key"
    fact_article ||--o{ bridge_article_keyword : "article_key"
    dim_keyword ||--o{ bridge_article_keyword : "keyword_key"
    fact_article ||--o{ bridge_article_publication_type : "article_key"
    dim_publication_type ||--o{ bridge_article_publication_type : "publication_type_key"

    fact_article {
        int article_key PK
        bigint pmid UK "dimension degeneree"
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
        bigint pmid PK "dimension degeneree"
        smallint author_position PK
        int author_key FK
        int affiliation_key FK
        int journal_key FK
        int pub_date_key FK
        boolean is_first_author
        boolean is_last_author
    }
    dim_date {
        int date_key PK "AAAAMM, MM=00 si mois inconnu"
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
        int country_key FK "pays de la revue"
    }
    dim_affiliation {
        int affiliation_key PK
        text affiliation_hash UK
        text affiliation_clean
        text institution_name
        text city
        int country_key FK "pays de l auteur"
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
        text author_nk UK "nom|prenom normalises"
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

## 4. Tables de faits

### `mart.fact_article` — grain : **une ligne par article distinct (PMID)**

| Colonne | Type | Source / règle |
|---|---|---|
| `article_key` | int PK | clé de substitution |
| `pmid` | bigint UK | `MedlineCitation/PMID` — dimension dégénérée, clé de dédoublonnage (Q1) |
| `pub_date_key` | int FK | `JournalIssue/PubDate` → AAAAMM (Q3, Q4) |
| `created_date_key` | int FK | `DateCreated` (deuxième rôle de `dim_date`) |
| `journal_key` | int FK | `MedlineJournalInfo/NlmUniqueID` (Q7) |
| `language_key` | int FK | première `Language` (Q5) — les 29 articles bilingues gardent leur langue principale |
| `status_key` | int FK | *junk dimension* (statuts + précision de la date) |
| `title` | text | `ArticleTitle` (texte complet, balises internes comprises) |
| `doi` | text | `ArticleId[@IdType=doi]`, préfixe `DOI:` supprimé (Q14) |
| `has_abstract` | boolean | Q15 |
| `abstract_length` | int | nombre de caractères, toutes sections concaténées |
| `nb_authors` | smallint | auteurs personnes + auteurs collectifs |
| `nb_affiliated_authors` | smallint | auteurs ayant au moins une affiliation |
| `nb_countries` | smallint | nombre de pays distincts des affiliations des auteurs (pays connus uniquement), calculé pendant l'ETL |
| `nb_mesh` / `nb_major_mesh` | smallint | Q13 |
| `nb_keywords` | smallint | |
| `has_mesh` | boolean | filtre pour l'analyse thématique (Q13) |
| `is_international` | boolean | `nb_countries ≥ 2` |
| `source_file` | text | traçabilité vers le fichier XML |

Les mesures de comptage sont **additives** sur toutes les dimensions. `is_international` est
un indicateur booléen : on l'agrège avec `COUNT(*) FILTER (WHERE is_international)`.

### `mart.fact_authorship` — grain : **une ligne par position d'auteur dans un article**

Table de faits sans mesure (*factless fact table*) : l'événement est « l'auteur X a signé l'article Y en position N ».
On l'analyse en **comptant** des lignes (nombre de signatures, d'auteurs distincts, de pays…).

| Colonne | Règle |
|---|---|
| `pmid`, `author_position` | clé primaire ; `pmid` = **dimension dégénérée** (aucune relation vers `fact_article`) ; position = ordre dans `AuthorList` (à partir de 1) |
| `author_key` | `dim_author` (Q9, Q10) |
| `affiliation_key` | **première** affiliation de l'auteur ; `-1` s'il n'en a pas (Q11). Le pays de l'auteur s'obtient par `dim_affiliation.country_key` |
| `journal_key` | recopiée depuis l'article (dimension partagée, §3.3) |
| `pub_date_key` | recopiée depuis l'article (dimension partagée, §3.3) |
| `is_first_author`, `is_last_author` | position = 1 / position = maximum |

Les paires de co-auteurs s'obtiennent par auto-jointure sur `pmid` avec `a.author_key < b.author_key`.

### Tables de liaison (article ↔ attributs multivalués)

| Table | Grain | Colonnes supplémentaires |
|---|---|---|
| `bridge_article_mesh` | article × descripteur MeSH | `is_major_topic` (descripteur **ou** l'un de ses qualificatifs marqué `MajorTopicYN=Y`), `nb_qualifiers` |
| `bridge_article_keyword` | article × mot-clé normalisé | — |
| `bridge_article_publication_type` | article × type de publication | — |

> ⚠️ **Requêtes à travers une table de liaison** : chaque article y apparaît une fois par valeur liée
> (35 778 lignes article × MeSH pour 2 608 articles indexés dans les fichiers valides). Pour compter des articles,
> utiliser `COUNT(DISTINCT article_key)` ; pour sommer une mesure d'article filtrée sur un MeSH, filtrer avec
> `EXISTS` plutôt qu'avec une jointure.

## 5. Dimensions

| Dimension | Clé naturelle | Attributs principaux | Règles / remarques |
|---|---|---|---|
| `dim_date` | `AAAAMM` | year, month, month_name, quarter, semester, `is_month_known` | Grain mensuel ; une ligne *année seule* par année (`MM = 00`). `MedlineDate` (`2015 Jul-Aug`) → premier mois ; `Season` → premier mois de la saison (Q3). Exposée par `vue_date_publication` et `vue_date_creation` |
| `dim_journal` | `nlm_unique_id` | title, iso_abbreviation, medline_ta, issn_print, issn_electronic, issn_linking, country_key | Titre de référence = variante la plus fréquente (Q7). SCD de type 1 (source statique) |
| `dim_affiliation` | md5 du texte nettoyé | affiliation_clean, institution_name, city, **country_key** | Adresses e-mail et mention « Electronic address: » supprimées ; institution extraite par heuristique (voir L3) ; pays extrait du texte de l'affiliation (flocon vers `dim_country`). Membre `-1` = « Unknown », pays `-1` (Q11) |
| `dim_country` | ISO 3166 alpha-2 | country_name, iso3, continent | Référentiel partagé en flocon : pays de la revue (via `dim_journal`) et pays de l'auteur (via `dim_affiliation`). Construit à partir de `ref.country` + `ref.country_alias` (États américains, `P.R. China`, `España`, `Korea`…) (Q8, Q12). Exposé par `vue_country_journal` et `vue_country_author` |
| `dim_author` | `author_nk` = `lower(unaccent(last_name))‖'|'‖lower(unaccent(fore_name))` | last_name, fore_name, initials, orcid, is_collective | Voir limite L1 (§7). Les auteurs collectifs ont pour clé `group:<nom>` (Q10). Séparée de `dim_affiliation` car un même chercheur change d'établissement |
| `dim_language` | code ISO 639-2 (minuscules) | language_name | Q5 |
| `dim_article_status` | combinaison des valeurs | medline_status, publication_status, pub_model, date_precision (`day`/`month`/`season`/`year`) | *Junk dimension* de Kimball (indicateurs à faible cardinalité) |
| `dim_mesh` | `descriptor_ui` | descriptor_name | Voir limite L4 |
| `dim_keyword` | `keyword_norm` (minuscules, espaces superflus supprimés) | keyword_display | 7 174 valeurs brutes → 6 444 valeurs normalisées |
| `dim_publication_type` | `type_name` normalisé | ui, category, is_funding_type | Les notices éditeur n'ont pas de `UI` : il est retrouvé à partir du nom (Q6). Catégories ci-dessous |

**Membres « inconnu »** : chaque dimension contient une ligne de clé **`-1`** (`Unknown`), afin
qu'aucune clé étrangère ne soit NULL.

**Catégories de types de publication** (`ref.publication_type_category`) :

| Catégorie | Types |
|---|---|
| Recherche primaire | Journal Article, Comparative Study, Multicenter Study, Observational Study, Evaluation Studies, Validation Studies, Case Reports, Technical Report |
| Essai clinique | Clinical Trial (+ Phase I/II/III), Randomized Controlled Trial, Controlled Clinical Trial, Clinical Study |
| Revue et synthèse | Review, Meta-Analysis, Practice Guideline, Consensus Development Conference |
| Financement (indicateur) | Research Support, * (6 variantes) → `is_funding_type = true` |
| Opinion et actualité | Comment, Editorial, Letter, Interview, News, Autobiography, Historical Article |
| Autre | English Abstract, Video-Audio Media, Congresses, Published Erratum |

## 6. Audit de l'ETL (schéma `meta`)

| Table | Grain | Rôle |
|---|---|---|
| `etl_run` | une ligne par exécution | début/fin, statut, nombre de lignes par couche |
| `etl_file_log` | une ligne par fichier et par exécution | `status` (`valid` / `repaired` / `quarantined`), `repair_rules`, `nb_articles`, `error` |
| `dq_check_result` | une ligne par contrôle et par exécution | nom du contrôle, valeur attendue, valeur obtenue, réussite |

Valeurs de rapprochement attendues pour le jeu de données actuel (issues du profilage) :
`4 036 fichiers = 3 883 valides + 103 réparés + 50 en quarantaine` → **3 984 articles** dans `fact_article`.

## 7. Limites connues de la V1 (expliquées)

Chaque limite est présentée de la même façon : **le problème**, **un exemple réel tiré des données**,
**la conséquence sur les analyses**, **ce que fait la V1** et **la solution prévue en V2**.

### L1 — Identifier un auteur de façon certaine est impossible

- **Le problème** : PubMed ne donne pas d'identifiant unique pour les auteurs. L'ORCID (l'équivalent
  d'un numéro d'identité de chercheur) n'est renseigné que pour 0,2 % des auteurs. On ne dispose donc
  que du nom et du prénom pour reconnaître une personne.
- **Exemples réels** :
  - *Homonymes* : « Wang Y » apparaît 44 fois. Derrière, il peut y avoir *Wang Yan*, *Wang Ying*,
    *Wang Yi*… et plusieurs personnes différentes peuvent porter exactement le même nom, par exemple
    deux chercheurs nommés *Wang Yan* dans deux universités chinoises.
  - *Même personne, lieux différents* : *Firas Abdollah* apparaît avec des affiliations en Italie et
    aux États-Unis, parce qu'il a changé d'établissement. Là, la clé nom + prénom le reconnaît correctement.
- **Conséquence** : deux homonymes sont comptés comme **une seule personne**, ce qui gonfle sa
  production. Le classement « auteurs les plus productifs » peut donc être faussé pour les noms très
  fréquents (Wang, Li, Zhang…).
- **Ce que fait la V1** : la clé d'un auteur = nom + prénom complets, sans accents et en minuscules. C'est
  plus précis que nom + initiale (on sépare déjà *Wang Yan* et *Wang Ying*), mais deux vrais homonymes
  restent fusionnés.
- **V2** : désambiguïsation. Deux signatures « Wang Yan » sont considérées comme la même personne
  seulement si elles partagent des co-auteurs ou une affiliation proche.

### L2 — Une seule affiliation retenue par auteur

- **Le problème** : un chercheur peut déclarer plusieurs établissements dans le même article
  (900 auteurs environ en déclarent 2 à 6). La V1 ne garde que le **premier**.
- **Exemple réel** : *Andreas Stang* déclare dans un même article :
  1. University Hospital of Essen, **Allemagne** ;
  2. Boston University, **États-Unis** ;
  3. German Consortium of Translational Cancer Research, **Allemagne**.

  La V1 ne garde que l'Allemagne.
- **Conséquence** : sa contribution n'est pas comptée pour les États-Unis ni pour Boston University.
  La collaboration internationale Allemagne–États-Unis de cet article peut ne pas être détectée.
- **Ampleur** : faible. Environ 6 % des auteurs affiliés (935 sur 15 520) ont plusieurs affiliations.
- **V2** : une table de liaison auteur ↔ affiliations pour garder toutes les affiliations.

### L3 — Le nom de l'institution est extrait par une règle approximative

- **Le problème** : l'affiliation est un texte libre (« Department of Urology, University of Texas,
  Dallas, TX, USA. »), pas des champs séparés. Pour en extraire l'institution, la V1 cherche le
  segment qui contient un mot-clé comme *University*, *Hospital*, *Institute*, *Center*…
- **Exemples réels où la règle échoue** :
  - « Universidad del Norte, Asunción, Paraguay » : le mot est en espagnol, pas en anglais ;
  - « International Agency for Research on Cancer, Lyon, France » : *Agency* n'est pas dans la liste ;
  - « CPO Piemonte, AOU Città della Salute… » : sigles italiens.
- **Conséquence** : certaines institutions ne sont pas reconnues ou sont mal nommées. Le classement
  des institutions est donc **indicatif**, alors que celui des **pays** est fiable grâce à la table de
  correspondance des pays.
- **V2** : rapprochement avec ROR (*Research Organization Registry*), un référentiel mondial gratuit
  qui donne un identifiant unique à chaque institution, avec ses variantes de noms dans plusieurs langues.

### L4 — Les sujets MeSH ne sont pas regroupés par famille

- **Le problème** : MeSH est un vocabulaire **hiérarchique** (un arbre). Par exemple, *Prostatic
  Neoplasms* et *Kidney Neoplasms* sont deux branches de *Urogenital Neoplasms*, elle-même rangée
  sous *Neoplasms*. Les fichiers XML contiennent le descripteur, **mais pas sa position dans l'arbre**.
- **Conséquence** : on peut compter les articles sur *Prostatic Neoplasms*, mais pas répondre
  directement à « combien d'articles portent sur les cancers urologiques en général ? ». Il faudrait
  lister à la main tous les descripteurs concernés.
- **V2** : charger le fichier officiel de l'arbre MeSH (fourni gratuitement par la NLM) pour regrouper
  les sujets par famille (*drill-down* / *roll-up* dans les tableaux de bord).

### L5 — Les financements ne sont pas modélisés

- **Le problème** : 23 % des articles listent leurs financements (agence et pays), par exemple
  « National Cancer Institute, United States ». La V1 n'exploite pas cette information.
- **Ce qui reste possible en V1** : le type de publication *Research Support, …* indique déjà **si**
  un article est financé et par quel grand type d'organisme (NIH, gouvernement américain, hors États-Unis).
  C'est l'indicateur `is_funding_type`.
- **Conséquence** : on ne peut pas répondre à « quelle agence finance le plus de recherches ? ».
- **V2** : `dim_funding_agency` + table de liaison `bridge_article_grant`.

### L6 — Toutes les données sont rechargées à chaque exécution

- **Le problème** : à chaque lancement, l'ETL vide les tables et recharge les 4 036 fichiers
  (chargement complet, ou *full load*).
- **Conséquence aujourd'hui** : aucune, car le chargement prend quelques secondes. Ce ne serait pas
  viable pour des millions d'articles ni pour des mises à jour quotidiennes.
- **V2** : chargement incrémental. On ne traite que les nouveaux articles (nouveau PMID) ou ceux qui
  ont été modifiés (champ `DateRevised` plus récent).

### Récapitulatif

| # | Limite | Analyses touchées | Gravité en V1 | Solution V2 |
|---|---|---|---|---|
| L1 | Homonymes d'auteurs fusionnés | Classement des auteurs | Moyenne (noms fréquents) | Désambiguïsation |
| L2 | Une seule affiliation par auteur | Pays, institutions, collaborations | Faible (~6 % des auteurs affiliés) | Liaison auteur ↔ affiliations |
| L3 | Institution extraite par heuristique | Classement des institutions | Moyenne | Référentiel ROR |
| L4 | MeSH sans hiérarchie | Regroupement des thématiques | Faible (le détail reste exact) | Arbre MeSH |
| L5 | Financements non modélisés | Analyse des financeurs | Faible (hors des 4 axes) | Dimension agence de financement |
| L6 | Rechargement complet | Performance, pas les résultats | Nulle aujourd'hui | Chargement incrémental |

## 8. Historique des corrections du modèle

| Version | Correction | Raison |
|---|---|---|
| 1.0 → 1.1 | `journal_key` ajoutée à `fact_authorship` | Rendre `dim_journal` partagée par les deux faits (*drill-across*) |
| 1.1 → 1.2 | Lien `fact_authorship.article_key → fact_article` supprimé ; `pmid` conservé comme dimension dégénérée | Éviter l'effet d'éventail et le produit cartésien entre faits de grains différents |
| 1.1 → 1.2 | `country_key` déplacée de `fact_authorship` vers `dim_affiliation` (flocon) | Respecter la hiérarchie PubMed Auteur → Affiliation → Pays |
| 1.1 → 1.2 | Vues de rôle sur `dim_date` et `dim_country` | Supprimer les boucles et les filtres ambigus dans l'outil de BI |

Justification détaillée : [Justification_Architecture_DWH_PubMed.pdf](Justification_Architecture_DWH_PubMed.pdf).
