# Vérifier l'entrepôt et explorer la couche gold

> Pipeline : [ETL_PIPELINE.md](ETL_PIPELINE.md) · Modèle : [DATA_MODEL.fr.md](../model/DATA_MODEL.fr.md)

Trois niveaux de vérification, du plus automatique au plus visuel :

| Niveau | Outil | Ce qu'il prouve |
|---|---|---|
| 1. Contrôles qualité de l'ETL | `python -m pubmed_dwh.pipeline` | 18 contrôles à chaque chargement (rapprochement, complétude, cohérence, couverture) |
| 2. Tests automatiques | `pytest` | 7 tests des règles de réparation XML + 22 tests de structure de la couche gold |
| 3. Audit visuel | pgAdmin 4 + `sql/checks/verify_gold.sql` | voir les tables, le schéma en étoile (ERD), suivre un article de bout en bout |

---

## 0. Pré-requis : la connexion fonctionne

Le mot de passe de `dwh_user` est celui de la ligne `DWH_PASSWORD` du fichier `.env`.
Si vous modifiez cette ligne, synchronisez le rôle dans PostgreSQL (demande le mot de passe `postgres`) :

```powershell
.\.venv\Scripts\python.exe -m pubmed_dwh.bootstrap
```

## 1. Relancer l'ETL et lire les contrôles

```powershell
.\.venv\Scripts\python.exe -m pubmed_dwh.pipeline
```

Résultat attendu : `Run N finished in ~30s`, puis le nombre de lignes de chaque table et `18/18 checks passed`.
Le code de sortie vaut 1 si un contrôle échoue. Tout est conservé dans `meta.etl_run`,
`meta.etl_file_log` (une ligne par fichier XML) et `meta.dq_check_result`.

## 2. Lancer les tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Résultat attendu : `29 passed`. Les tests de [tests/test_mart.py](../../tests/test_mart.py) vérifient :

- **Structure** : les 10 dimensions, 2 faits, 3 tables de liaison et 4 vues de rôle existent ; chaque colonne `*_key`
  d'un fait ou d'une liaison est une clé étrangère ; **aucune clé étrangère entre les deux faits** ;
  seules `dim_journal` et `dim_affiliation` pointent vers `dim_country` (flocon ciblé).
- **Grain** : une ligne par PMID dans `fact_article`, une ligne par (PMID, position) dans `fact_authorship`.
- **Membres inconnus** : une ligne `-1` dans chaque dimension, aucune clé étrangère NULL.
- **Cohérence métier** : `sum(nb_authors)` = lignes de `fact_authorship` ; un premier et un dernier auteur par article ;
  `is_international` cohérent avec `nb_countries` ; mêmes `journal_key` / `pub_date_key` dans les deux faits.
- **Dernier chargement** : statut `success` et aucun contrôle en échec.

Si PostgreSQL n'est pas joignable, ces tests sont **ignorés** (`skipped`) et non en échec : lisez la raison avec `pytest -rs`.

## 3. Explorer les données dans pgAdmin 4

pgAdmin 4 est installé avec PostgreSQL 18 (menu Démarrer → *pgAdmin 4*).

### 3.1 Se connecter avec le compte de l'entrepôt

1. Clic droit sur **Servers** → **Register → Server…**
2. Onglet *General* : Name = `PubMed DWH`.
3. Onglet *Connection* : Host = `localhost`, Port = `5432`, Maintenance database = `pubmed_dwh`,
   Username = `dwh_user`, Password = la valeur `DWH_PASSWORD` de `.env`.
4. **Save**. Dépliez : `PubMed DWH → Databases → pubmed_dwh → Schemas`.

Vous voyez les 5 schémas, c'est-à-dire l'architecture en couches :

| Schéma | Couche | Contenu |
|---|---|---|
| `staging` | bronze | 6 tables `stg_*`, copie brute du XML (texte, doublons inclus) |
| `core` | silver | `article`, `author_signature`, `affiliation` : nettoyées, typées, dédoublonnées |
| `mart` | **gold** | le modèle en étoile : `dim_*`, `fact_*`, `bridge_*`, vues `vue_*` |
| `meta` | audit | `etl_run`, `etl_file_log`, `dq_check_result` |
| `ref` | référentiel | pays, alias de pays, langues, catégories de types de publication |

### 3.2 Voir le schéma en étoile (ERD)

1. Clic droit sur la base `pubmed_dwh` → **ERD For Database** (*Outil ERD*).
2. pgAdmin dessine toutes les tables avec leurs clés. Ne gardez que le schéma `mart`
   (sélectionnez les tables des autres schémas et supprimez-les **du diagramme** : la base n'est pas modifiée).
3. Bouton **Auto align** pour réorganiser.

À vérifier sur le diagramme :

- `fact_article` et `fact_authorship` au centre, **sans lien entre eux** ;
- `dim_date` et `dim_journal` reliées aux **deux** faits (dimensions conformes) ;
- `dim_country` reliée seulement à `dim_journal` et `dim_affiliation` (flocon) ;
- les 3 `bridge_*` entre `fact_article` et `dim_mesh` / `dim_keyword` / `dim_publication_type`.

Le diagramme est en lecture seule tant que vous ne cliquez pas sur *Generate SQL* : rien ne change dans la base.

### 3.3 Regarder le contenu d'une table

Clic droit sur une table (par exemple `mart → Tables → fact_article`) → **View/Edit Data → First 100 Rows**.
Onglet **Properties** / **Columns** / **Constraints** pour les types, clés primaires et étrangères.
Les commentaires (grain, rôle) sont visibles dans l'onglet *Properties*.

### 3.4 Lancer le script d'audit

1. Sélectionnez la base `pubmed_dwh` → **Tools → Query Tool**.
2. Bouton *Open File* → [sql/checks/verify_gold.sql](../../sql/checks/verify_gold.sql).
3. Sélectionnez **un bloc** (une requête) et appuyez sur **F5**. Chaque bloc indique en commentaire le résultat attendu.

| Bloc | Vérification | Attendu |
|---|---|---|
| 1 | historique des chargements, contrôles, fichiers | dernier run `success`, 18 contrôles `true`, 3 883 / 103 / 50 fichiers |
| 2 | rapprochement staging → core → gold | 4 015 → 3 984 → 3 984 articles |
| 3 | inventaire de la couche gold | 10 dim, 2 faits, 3 liaisons, 4 vues |
| 4 | clés primaires et étrangères | aucune FK `fact_authorship → fact_article` |
| 5 | grain (doublons) | 0 ligne pour chaque requête |
| 6 | membres inconnus `-1` | 10 membres ; 0 inconnu pour revue, date, langue, auteur |
| 7 | cohérence métier | toutes les colonnes `ok_*` à `true` |
| 8 | **un article de bout en bout** | le même titre et le même fichier dans les 3 couches, puis ses auteurs et ses MeSH |
| 9 | double comptage par une table de liaison | 36 238 lignes contre 2 642 articles distincts |
| 10 | *drill-across* entre les deux faits | articles et auteurs distincts par revue |
| 11 | analyses rapides avec les vues de rôle | articles par année, pays des auteurs, pays des revues |

Pour exécuter tout le fichier en ligne de commande :

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U dwh_user -d pubmed_dwh -f sql/checks/verify_gold.sql
```

### 3.5 Contrôle croisé avec le XML source

Le bloc 8 affiche `source_file`. Ouvrez ce fichier dans `data/` et comparez :
le titre (`ArticleTitle`), la revue (`Journal/Title`), l'année (`PubDate`), le nombre d'auteurs (`Author`) et les MeSH (`MeshHeading`).
C'est la preuve la plus directe que l'ETL restitue fidèlement la source.
