# Tableau de bord Power BI — guide pas à pas

> Fichiers : [measures.dax](measures.dax) (mesures à coller) · [theme_pubmed_dwh.json](theme_pubmed_dwh.json) (thème) ·
> requêtes SQL de référence : [sql/analysis/](../sql/analysis/) · modèle : [DATA_MODEL.fr.md](../docs/model/DATA_MODEL.fr.md)

Durée estimée : 2 h 30 à 3 h. Le fichier final est à enregistrer sous `powerbi/PubMed_DWH.pbix`.

**Principe :** Power BI importe la couche gold **telle qu'elle est** (le modèle en étoile du schéma `mart`).
Aucun calcul métier n'est refait dans Power BI : il ne contient que des relations, des mesures DAX et des visuels.
Chaque chiffre du tableau de bord a une valeur de référence calculée en SQL (entre crochets ci-dessous) :
si Power BI donne la même valeur, le modèle est bien relié.

---

## Étape 1 — Réglage indispensable avant d'importer (2 min)

**Fichier → Options et paramètres → Options → Fichier actif → Chargement des données** :

- **décocher** « Détecter automatiquement les nouvelles relations après le chargement des données ».
- **décocher** « Date/heure automatique » (le modèle a sa propre dimension date).

Pourquoi : Power BI relierait automatiquement `fact_authorship[pmid]` à `fact_article[pmid]`,
c'est-à-dire **un lien fait-fait**, exactement ce que le modèle v1.2 interdit.

## Étape 2 — Se connecter à PostgreSQL (5 min)

1. **Accueil → Obtenir les données → Plus… → Base de données PostgreSQL**.
2. Serveur : `localhost` · Base de données : `pubmed_dwh` · Mode : **Importer**.
3. Identifiants : onglet **Base de données** · utilisateur `dwh_user` · mot de passe = `DWH_PASSWORD` du fichier `.env`.
4. Si Power BI signale que la connexion chiffrée a échoué, acceptez la connexion non chiffrée
   (serveur local, aucune donnée ne quitte votre poste).

## Étape 3 — Choisir les objets à importer (5 min)

Dans le navigateur, cochez exactement ces **18 objets** :

| Groupe | Objets |
|---|---|
| Faits | `mart.fact_article`, `mart.fact_authorship` |
| Liaisons | `mart.bridge_article_mesh`, `mart.bridge_article_keyword`, `mart.bridge_article_publication_type` |
| Dimensions | `mart.dim_journal`, `mart.dim_affiliation`, `mart.dim_author`, `mart.dim_language`, `mart.dim_article_status`, `mart.dim_mesh`, `mart.dim_keyword`, `mart.dim_publication_type` |
| Vues de rôle | `mart.vue_date_publication`, `mart.vue_date_creation`, `mart.vue_country_journal`, `mart.vue_country_author` |
| Audit | `meta.vue_dq_last_run`, `meta.vue_file_log_last_run` |

> **Ne pas importer `dim_date` ni `dim_country`** : les vues de rôle les remplacent.
> Une même table `dim_country` reliée à la fois aux revues et aux affiliations créerait deux chemins
> de filtre (ambiguïté) ; deux vues = deux rôles indépendants (pays de la revue / pays de l'auteur).

Cliquez **Transformer les données**, puis renommez chaque requête en supprimant le préfixe
(`mart fact_article` → `fact_article`, `meta vue_dq_last_run` → `vue_dq_last_run`, etc.). Les mesures DAX utilisent ces noms courts.
**Fermer et appliquer.** Lignes attendues : `fact_article` 3 984, `fact_authorship` 29 438, `bridge_article_mesh` 36 238.

## Étape 4 — Créer les relations (15 min)

Vue **Modèle**. Vérifiez qu'aucune relation n'a été créée automatiquement, puis créez celles-ci
(**Gérer les relations → Nouveau**) :

| # | De (côté plusieurs) | Vers (côté un) | Direction du filtre |
|---|---|---|---|
| 1 | `fact_article[pub_date_key]` | `vue_date_publication[pub_date_key]` | Unique |
| 2 | `fact_article[created_date_key]` | `vue_date_creation[created_date_key]` | Unique |
| 3 | `fact_article[journal_key]` | `dim_journal[journal_key]` | Unique |
| 4 | `fact_article[language_key]` | `dim_language[language_key]` | Unique |
| 5 | `fact_article[status_key]` | `dim_article_status[status_key]` | Unique |
| 6 | `fact_authorship[pub_date_key]` | `vue_date_publication[pub_date_key]` | Unique |
| 7 | `fact_authorship[journal_key]` | `dim_journal[journal_key]` | Unique |
| 8 | `fact_authorship[author_key]` | `dim_author[author_key]` | Unique |
| 9 | `fact_authorship[affiliation_key]` | `dim_affiliation[affiliation_key]` | Unique |
| 10 | `dim_journal[country_key]` | `vue_country_journal[journal_country_key]` | Unique |
| 11 | `dim_affiliation[country_key]` | `vue_country_author[author_country_key]` | Unique |
| 12 | `bridge_article_mesh[article_key]` | `fact_article[article_key]` | **Les deux** |
| 13 | `bridge_article_mesh[mesh_key]` | `dim_mesh[mesh_key]` | Unique |
| 14 | `bridge_article_keyword[article_key]` | `fact_article[article_key]` | **Les deux** |
| 15 | `bridge_article_keyword[keyword_key]` | `dim_keyword[keyword_key]` | Unique |
| 16 | `bridge_article_publication_type[article_key]` | `fact_article[article_key]` | **Les deux** |
| 17 | `bridge_article_publication_type[publication_type_key]` | `dim_publication_type[publication_type_key]` | Unique |

Toutes en **plusieurs-à-un (*:1)**, actives. **Aucune relation entre `fact_article` et `fact_authorship`.**

Ce que montre ce schéma (à commenter à l'oral) :

- **Dimensions conformes** : `vue_date_publication` et `dim_journal` filtrent les **deux** faits.
- **Flocon ciblé** : pays → revue → faits, et pays → affiliation → `fact_authorship`.
- **Tables de liaison** : seules relations bidirectionnelles, pour qu'un filtre sur un descripteur MeSH
  « remonte » jusqu'aux articles. Le filtre agit sur les lignes de `fact_article` : pas de double comptage.
- **Drill-across** : les deux faits se combinent par la clé dégénérée `pmid` dans les mesures (`TREATAS`), jamais par une relation.

### Mise en forme du modèle (10 min)

Ces trois réglages ne changent aucun chiffre. Ils rendent le modèle plus propre à utiliser quand vous construisez les visuels.

> **Repères dans Power BI Desktop** : à gauche, trois icônes empilées permettent de changer de vue :
> **Rapport** (graphique), **Table** (grille) et **Modèle** (trois carrés reliés).
> À droite, le volet **Données** liste les tables. Cliquez sur la flèche `>` d'une table pour voir ses colonnes.

#### A. Masquer les colonnes techniques

**Pourquoi** : les colonnes `*_key` (`journal_key`, `author_key`…) sont des numéros internes.
Elles servent uniquement aux relations, pas à l'analyse. Masquées, elles n'apparaissent plus dans le volet
**Données** quand vous construisez un visuel, et vous ne risquez plus de glisser `author_key` dans un graphique par erreur.
Une colonne masquée fonctionne toujours : les relations et les mesures DAX continuent de l'utiliser.

**Méthode rapide (vue Modèle, plusieurs colonnes d'un coup)** :

1. Cliquez sur l'icône **Modèle** à gauche.
2. Dans le volet **Données** à droite, dépliez `fact_article`.
3. Cliquez sur `article_key`, puis **Ctrl + clic** sur chacune des autres colonnes qui finissent par `_key`
   (`pub_date_key`, `created_date_key`, `journal_key`, `language_key`, `status_key`).
4. Clic droit sur l'une des colonnes sélectionnées → **Masquer dans la vue rapport**.
   Les colonnes deviennent grisées, avec une icône d'œil barré.
5. Recommencez pour chaque table de la liste ci-dessous.

| Table | Colonnes à masquer |
|---|---|
| `fact_article` | toutes les colonnes `*_key` |
| `fact_authorship` | toutes les colonnes `*_key` |
| `dim_journal`, `dim_affiliation` | la colonne de clé **et** `country_key` |
| `dim_author`, `dim_language`, `dim_article_status`, `dim_mesh`, `dim_keyword`, `dim_publication_type` | la colonne de clé (`author_key`, `language_key`…) |
| `vue_date_publication`, `vue_date_creation` | `pub_date_key` / `created_date_key` |
| `vue_country_journal`, `vue_country_author` | `journal_country_key` / `author_country_key` |
| `bridge_article_mesh` | `article_key`, `mesh_key`, `nb_qualifiers` → **garder visible `is_major_topic`** |
| `bridge_article_keyword` | **toutes** ses colonnes : clic droit sur le nom de la table → **Masquer dans la vue rapport** |
| `bridge_article_publication_type` | **toutes** ses colonnes, de la même façon |

Pourquoi garder `is_major_topic` : il peut servir de segment ou de filtre (« sujets majeurs uniquement »).
Les autres colonnes des tables de liaison ne servent qu'à faire le lien, l'utilisateur n'a pas à les voir.

**Ne masquez pas** `pmid` dans les deux faits : il est utile pour retrouver un article
(et les mesures de drill-across l'utilisent, mais elles marcheraient aussi s'il était masqué).

**Vérification** : passez en vue **Rapport**. Dans le volet **Données**, aucune colonne `_key` ne doit apparaître,
et les tables `bridge_article_keyword` et `bridge_article_publication_type` ne doivent plus être affichées.
Pour tout revoir temporairement : clic droit dans le volet **Données** → **Afficher tout**.

#### B. Trier les mois dans l'ordre du calendrier

**Pourquoi** : `pub_month_name` contient du texte (« January », « February »…). Par défaut, Power BI trie le texte
par ordre alphabétique : April, August, December… Il faut lui dire de trier par le numéro du mois, `pub_month`.

1. Cliquez sur l'icône **Table** à gauche (la grille).
2. Dans le volet **Données** à droite, cliquez sur la table `vue_date_publication`.
   Le contenu de la table s'affiche au centre.
3. Cliquez sur l'**en-tête** de la colonne `pub_month_name` (le titre de la colonne au-dessus de la grille).
   L'onglet **Outils de colonne** apparaît dans le ruban en haut.
4. **Outils de colonne → Trier par colonne** → choisissez **`pub_month`**.

**Vérification** : en vue Rapport, créez un tableau temporaire avec `pub_month_name` et `Articles`.
Les mois doivent apparaître dans l'ordre January → December. Supprimez ensuite ce tableau.

Vous verrez aussi « Unknown month » (numéro 0) en premier : ce sont les articles dont la date n'a que l'année
(794 articles, voir page 5). C'est normal, ne le supprimez pas.
Le tri ne peut pas échouer : chaque nom de mois correspond à un seul numéro (vérifié dans la base).

Facultatif : faites la même chose dans `vue_date_creation` (nom du mois → numéro du mois).

#### C. Déclarer les colonnes « pays » comme des pays

**Pourquoi** : la carte choroplèthe (page 2) doit comprendre que « France » est un pays et non un simple texte.
Sinon, elle risque de placer « Georgia » aux États-Unis ou « Jersey » ailleurs qu'au bon endroit.

1. Restez dans la vue **Table**. Cliquez sur la table `vue_country_author` dans le volet **Données**.
2. Cliquez sur l'en-tête de la colonne `author_country`.
3. **Outils de colonne → Catégorie de données** (liste déroulante, « Non classé » par défaut) → **Pays/région**.
4. Recommencez avec `vue_country_journal` → colonne `journal_country` → **Pays/région**.

Facultatif, pour une carte plus précise : catégorie **Continent** sur `author_continent` et `journal_continent`.

**Vérification** : dans le volet **Données**, une petite icône de globe apparaît à côté de `author_country`
et de `journal_country`.

#### D. Ranger la vue Modèle et faire la capture d'écran

**Pourquoi** : cette capture montre au jury et aux recruteurs que le modèle en étoile est propre.

1. Cliquez sur l'icône **Modèle**.
2. Faites glisser les tables par leur barre de titre pour les placer ainsi :
   - au centre, `fact_article` à gauche et `fact_authorship` à droite, avec un espace vide entre eux (aucun trait ne doit les relier) ;
   - entre les deux, en haut : `vue_date_publication` et `dim_journal` (dimensions partagées : elles ont un trait vers chacun des deux faits) ;
   - à gauche de `fact_article` : `dim_language`, `dim_article_status`, `vue_date_creation`, puis les 3 tables de liaison avec, plus à gauche, `dim_mesh`, `dim_keyword` et `dim_publication_type` ;
   - à droite de `fact_authorship` : `dim_author` et `dim_affiliation`, puis `vue_country_author` à côté de `dim_affiliation` ;
   - au-dessus de `dim_journal` : `vue_country_journal` ;
   - à l'écart, dans un coin : `vue_dq_last_run` et `vue_file_log_last_run` (tables d'audit, sans relation).
3. Pour réduire une table trop haute : clic droit sur sa barre de titre → **Réduire** (seul le titre et les colonnes de relation restent visibles).
4. Bouton **Ajuster à la page** (en bas à droite de la vue Modèle) pour que tout tienne à l'écran.
5. Capture : touche **Windows + Maj + S** → sélectionnez la zone → collez dans Paint → enregistrez sous
   `docs/img/powerbi_model.png`.

**Vérification** : comptez les traits sur la capture. Il y en a 17, aucun ne relie `fact_article` à `fact_authorship`,
et seuls les 3 traits des tables de liaison ont une double flèche (filtre dans les deux sens).

## Étape 5 — Mesures DAX (20 min)

Ouvrez [measures.dax](measures.dax). Pour chaque bloc : sélectionnez la table indiquée →
**Outils de table → Nouvelle mesure** → collez → Entrée. Formats : pourcentages en `%` avec 1 décimale,
`Auteurs par article` avec 1 décimale, les autres en nombre entier avec séparateur de milliers.
Créez aussi les 2 colonnes calculées `Taille équipe` et `Taille équipe ordre` en fin de fichier.

**Test immédiat** : une carte avec chaque mesure, sans aucun filtre, doit afficher les valeurs entre crochets
(`Articles` 3 984, `Auteurs distincts` 23 365, `% international` 10,5 %, `Couverture pays` 98,2 %…).

## Étape 6 — Thème (1 min)

**Affichage → Thèmes → Parcourir les thèmes** → `powerbi/theme_pubmed_dwh.json`.
Palette catégorielle vérifiée pour le daltonisme. Couleurs vertes / rouges réservées aux statuts PASS / FAIL.


## Étape 7 — Construire les 5 pages du rapport (1 h 30)

Cette étape se fait entièrement dans la vue **Rapport** (icône graphique, en haut à gauche).
Elle est découpée en deux parties :

- **7.0 — Les 10 gestes de base** : chaque visuel du rapport se construit avec ces mêmes gestes. Lisez-les une fois.
- **7.1 à 7.5 — Les recettes des 5 pages** : chaque visuel est une liste numérotée qui renvoie aux gestes
  (par exemple « G3 » = geste 3). Après chaque visuel, comparez avec la **valeur attendue** :
  si c'est la même, passez au suivant.

> **Repères à l'écran (vue Rapport)**
> - Au centre : la **page** (le canevas blanc). En bas : les **onglets de pages** (« Page 1 », bouton **+**).
> - À droite, trois volets côte à côte (s'ils sont fermés : ruban **Affichage** → cochez *Filtres*, *Visualisations*, *Données*) :
>   - **Filtres** : les filtres du visuel sélectionné, de la page, de tout le rapport ;
>   - **Visualisations** : la grille d'icônes de visuels, et en dessous les **emplacements** (Axe X, Axe Y, Valeurs…) ;
>     l'icône **pinceau** juste au-dessus ouvre la mise en forme ;
>   - **Données** : vos tables, leurs colonnes et les mesures (icône calculatrice).

### 7.0 — Les 10 gestes de base

**G1 — Créer un visuel.** Cliquez sur une zone **vide** de la page (pour ne rien avoir de sélectionné),
puis cliquez sur l'icône du visuel dans le volet **Visualisations**. Survolez une icône pour lire son nom.
Un cadre vide apparaît : faites-le glisser par son bord pour le déplacer, tirez un coin pour le redimensionner.

| Nom du visuel dans le guide | Nom exact au survol de l'icône |
|---|---|
| Carte (chiffre clé) | *Carte* (ou *Carte (nouveau)*) |
| Histogramme | *Histogramme groupé* (barres verticales) |
| Barres horizontales | *Graphique à barres groupées* |
| Courbe | *Graphique en courbes* |
| Tableau | *Tableau* |
| Matrice | *Matrice* |
| Segment | *Segment* (icône entonnoir sur un tableau) |
| Carte du monde | *Carte remplie* (carte coloriée par pays) |

**G2 — Placer les champs.** Le visuel étant sélectionné (cadre entouré), faites glisser une colonne ou une mesure
depuis le volet **Données** vers l'**emplacement** indiqué dans le volet **Visualisations** (Axe X, Axe Y, Valeurs…).
Astuce : la loupe en haut du volet **Données** permet de chercher un champ par son nom (« Articles », « pub_year »…).
Pour retirer un champ : cliquez sur la croix à côté de lui dans l'emplacement.

**G3 — Écrire le titre.** Visuel sélectionné → **pinceau** (*Mettre en forme votre visuel*) → onglet **Général**
→ **Titre** → champ **Texte** : tapez la phrase du guide. Un bon titre dit la conclusion, pas le nom des champs.

**G4 — Exclure le pays « Unknown ».** Visuel sélectionné → volet **Filtres** → section *Filtres sur ce visuel* →
cliquez sur le champ pays (ex. `author_country`) pour le déplier → **Type de filtre : Filtrage de base** →
cochez **Sélectionner tout**, puis **décochez « Unknown »**.
Si le champ pays n'apparaît pas dans *Filtres sur ce visuel* : faites-le glisser depuis le volet **Données**
dans la zone *Ajouter des champs de données ici*.

**G5 — Garder seulement les N premiers (Top N).** Volet **Filtres** → *Filtres sur ce visuel* → dépliez le champ
de catégorie (ex. `title`) → **Type de filtre : N premiers** → *Afficher les éléments* : **Haut**, tapez **10** →
*Par valeur* : faites glisser la mesure (ex. `Articles`) depuis le volet **Données** → cliquez **Appliquer le filtre**
(en bas à droite du filtre, c'est facile à oublier).

**G6 — Filtrer sur une valeur Vrai/Faux.** Volet **Filtres** → faites glisser la colonne (ex. `is_first_author`)
dans *Filtres sur ce visuel* → **Filtrage de base** → cochez uniquement **True** (ou **False** selon le guide).

**G7 — Trier.** Survolez le visuel → **…** (Plus d'options) en haut à droite → **Trier l'axe** → choisissez la mesure,
puis à nouveau **…** → **Trier l'axe** → **Tri décroissant**.
Dans un **tableau**, il suffit de cliquer sur l'en-tête de la colonne (un deuxième clic inverse l'ordre).

**G8 — Format d'une mesure.** Dans le volet **Données**, cliquez sur la mesure (pas sur la case à cocher) → ruban
**Outils de mesure** → bouton **%** pour un pourcentage, nombre de décimales dans la case à côté.
À faire une seule fois par mesure : le format s'applique ensuite à tous les visuels.

**G9 — Ajouter une note de texte.** Ruban **Insérer** → **Zone de texte** → tapez le texte → placez la zone
sous le visuel concerné. Taille de police 10 à 11, couleur grise, pour qu'elle reste discrète.

**G10 — Créer et nommer une page.** Bouton **+** en bas, à droite des onglets → **double-clic** sur le nom
du nouvel onglet → tapez le nom → Entrée. Commencez par renommer « Page 1 » en « Vue d'ensemble ».

**Disposition commune à toutes les pages** (même gabarit partout, le rapport paraît plus professionnel) :

```
┌──────────────────────────────────────────────────────────────┐
│ Titre de la page (zone de texte, 20 pt)     [Segment][Segment]│  ← bande du haut
├──────────────────────────────────────────────────────────────┤
│ [Carte] [Carte] [Carte] [Carte] [Carte]                      │  ← chiffres clés
├──────────────────────────────┬───────────────────────────────┤
│ Grand visuel principal       │ Visuel secondaire             │
├──────────────────────────────┴───────────────────────────────┤
│ Note grise (limite, source)                                  │  ← G9
└──────────────────────────────────────────────────────────────┘
```

Pour que les segments filtrent **toutes** les pages : sélectionnez le segment → ruban **Affichage** →
**Synchroniser les segments** → dans le volet qui s'ouvre, cochez les deux cases (synchroniser + visible) pour chaque page.

---

### 7.1 — Page « Vue d'ensemble »

Renommez « Page 1 » en **Vue d'ensemble** (G10). Ajoutez le titre de page avec une zone de texte (G9, 20 pt).

**Visuel 1 — 5 chiffres clés (cartes)**

1. G1 → *Carte*.
2. G2 : mesure `Articles` → emplacement **Champs**. La carte affiche **3 984**.
3. Sélectionnez la carte → **Ctrl + C** puis **Ctrl + V** quatre fois. Alignez les 5 cartes sur une ligne.
4. Dans chaque copie, remplacez le champ (croix puis G2) par : `Revues`, `Auteurs distincts`,
   `Auteurs par article`, `% international`.
5. Si `Auteurs par article` affiche 7,39… ou `% international` affiche 0,10 : appliquez G8 (1 décimale, %).

Valeurs attendues : **3 984 · 1 073 · 23 365 · 7,4 · 10,5 %**.

**Visuel 2 — Articles par année (histogramme)**

1. G1 → *Histogramme groupé*.
2. G2 : `vue_date_publication[pub_year]` → **Axe X** ; `Articles` → **Axe Y** ; `Évolution vs N-1` → **Info-bulles**.
3. Si l'axe affiche « 2 012, 2 013… » ou une échelle continue : pinceau → **Visuel** → **Axe X** → **Type : Catégorie**.
4. G3, titre : « Deux années dominent le corpus : 2013 et 2015 ».

Valeurs attendues : **2012 : 12 · 2013 : 1 757 · 2014 : 390 · 2015 : 1 475 · 2016 : 350**.
Survolez la barre 2015 : l'info-bulle montre l'évolution par rapport à 2014.

**Visuel 3 — Top 10 des revues (barres horizontales)**

1. G1 → *Graphique à barres groupées*.
2. G2 : `dim_journal[title]` → **Axe Y** ; `Articles` → **Axe X**.
3. G5 : Top **10** de `title` par `Articles`, puis **Appliquer le filtre**.
4. G7 : tri décroissant par `Articles`.
5. G3, titre : « PloS one publie le plus d'articles du corpus ».

Valeurs attendues : **PloS one 157 · The Prostate 94 · Oncotarget 80** en tête.

**Visuel 4 — Catégories de publication (barres horizontales)**

1. G1 → *Graphique à barres groupées*.
2. G2 : `dim_publication_type[category]` → **Axe Y** ; `Articles` → **Axe X**. G7 décroissant.
3. G3, titre : « Presque tous les articles sont de la recherche primaire ».

Valeurs attendues : **Primary research 3 953 · Funding 1 948 · Review 562**.
N'utilisez pas d'anneau ou de secteurs : un article peut avoir plusieurs catégories, la somme dépasse 3 984.

**Visuel 5 — Segments (filtres cliquables)**

1. G1 → *Segment* ; G2 : `vue_date_publication[pub_year]` → **Champ**.
2. Pinceau → **Visuel** → **Paramètres du segment** → **Style : Vignette** (boutons cliquables) ou *Liste déroulante*.
3. Recommencez avec `dim_language[language_name]`.
4. Placez les deux segments dans la bande du haut, puis **Synchroniser les segments** (voir plus haut) pour `pub_year`.

**Note (G9)** : « Volume = échantillon de 4 036 fichiers fourni pour le projet, pas la production mondiale. »

**Test de la page** : cliquez sur **2015** dans le segment → la carte `Articles` affiche **1 475**.
Cliquez à nouveau sur 2015 pour retirer le filtre.

---

### 7.2 — Page « Auteurs & institutions »

Nouvelle page (G10) : **Auteurs & institutions**.

> **Avant la carte du monde** : si l'icône *Carte remplie* est grisée ou affiche un message d'erreur, activez-la :
> **Fichier → Options et paramètres → Options → Global → Sécurité** → cochez
> *Utiliser les visuels Carte et Carte remplie* → OK → **fermez et rouvrez Power BI** (enregistrez avant).
> Si vous ne voulez pas l'activer, remplacez la carte par des barres horizontales (même champs, Top 15).

**Visuel 1 — Carte du monde des pays d'auteurs**

1. G1 → *Carte remplie*.
2. G2 : `vue_country_author[author_country]` → **Emplacement** ; `Articles signés` → **Info-bulles**.
3. Pour colorier selon le volume : pinceau → **Visuel** → **Couleurs de remplissage** → bouton **fx** →
   *Style de mise en forme* : **Dégradé** → *Sur quel champ* : `Articles signés` → OK.
4. G4 : exclure « Unknown ».
5. G3, titre : « Les États-Unis signent un article sur trois ».

Valeurs attendues (survol) : **États-Unis 1 399 · Chine 359 · Italie 245**.

**Visuel 2 — Continent du premier auteur (barres)**

1. G1 → *Graphique à barres groupées*.
2. G2 : `vue_country_author[author_continent]` → **Axe Y** ; `Articles signés` → **Axe X**.
3. G6 : `fact_authorship[is_first_author]` = **True**.
4. G4 sur `author_continent` (décochez « Unknown »). G7 décroissant.
5. G3, titre : « Amérique du Nord et Europe dominent la première signature ».

Valeurs attendues : **Amérique du Nord 1 469 · Europe 1 238 · Asie 823** (noms en anglais dans les données).

**Visuel 3 — Top auteurs (tableau)**

1. G1 → *Tableau*.
2. G2 : `dim_author[last_name]`, `dim_author[fore_name]`, puis `Articles signés`, dans l'emplacement **Colonnes**.
3. G6 : `dim_author[is_collective]` = **False** (on retire les groupes d'auteurs du type « XYZ Study Group »).
4. G7 : cliquez sur l'en-tête **Articles signés** jusqu'à avoir le tri décroissant.
5. G3, titre : « Les auteurs les plus productifs ».

Valeurs attendues en tête : **Graefen M. 27 · Briganti A. 24 · Montorsi F. 19**.

**Visuel 4 — Top institutions (tableau)**

1. G1 → *Tableau*. G2 : `dim_affiliation[institution_name]`, `vue_country_author[author_country]`, `Articles signés`.
2. Volet **Filtres** → `institution_name` → **Filtrage avancé** → *Afficher les éléments lorsque la valeur* :
   **n'est pas vide** → **Appliquer le filtre**.
3. G7 décroissant sur `Articles signés`. G3, titre : « Institutions les plus présentes ».

Valeurs attendues : **University of California 55 · National Cancer Institute 42**.

**Visuel 5 — Pays de l'auteur × pays de la revue (matrice)**

C'est le visuel qui démontre les **vues de rôle** : la même table `dim_country` joue deux rôles dans un seul visuel.

1. G1 → *Matrice*.
2. G2 : `vue_country_author[author_country]` → **Lignes** ; `vue_country_journal[journal_country]` → **Colonnes** ;
   `Articles signés` → **Valeurs**.
3. G6 : `fact_authorship[is_first_author]` = **True** (on compte chaque article une fois, par son premier auteur).
4. G4 sur `author_country`. Puis G5 sur `author_country` : Top **10** par `Articles signés`.
5. G5 sur `journal_country` : Top **5** par `Articles signés` (sinon il y a trop de colonnes).
6. Lisibilité : pinceau → **Visuel** → **Éléments de cellule** → activez **Couleur d'arrière-plan** (dégradé).
7. G3, titre : « Les auteurs américains publient surtout dans des revues américaines ».

Valeurs attendues : **ligne United States / colonne United States = 765 · United States / United Kingdom = 228 ·
China / United States = 123**.

**Visuel 6 — 2 cartes** : `% signatures avec affiliation` et `Couverture pays` (G1 + G2 + G8).
Valeurs attendues : **54,8 % · 98,2 %**.

**Notes (G9)** : « Auteurs homonymes fusionnés (ex. Wang Y) — limite L1 » et
« University of California regroupe plusieurs campus — limite L3 ».

---

### 7.3 — Page « Collaborations »

Nouvelle page (G10) : **Collaborations**.

**Visuel 1 — Auteurs par article et par année (histogramme)**

1. G1 → *Histogramme groupé*. G2 : `pub_year` → **Axe X** ; `Auteurs par article` → **Axe Y**. Axe X en *Catégorie* (voir 7.1).
2. Pinceau → **Visuel** → **Étiquettes de données** : activé (affiche la valeur sur chaque barre).
3. G3, titre : « Les équipes grossissent : de 4,2 à 7,8 auteurs par article ».

Valeurs attendues : **4,2 → 7,0 → 7,4 → 7,7 → 7,8** (2012 → 2016).

**Visuel 2 — Part d'articles internationaux (courbe, graphique séparé)**

1. G1 → *Graphique en courbes*. G2 : `pub_year` → **Axe X** ; `% international` → **Axe Y**.
2. Étiquettes de données activées. G3, titre : « La part internationale passe de 0,2 % à 24,6 % ».
3. **Note obligatoire (G9) juste sous la courbe** :
   « La hausse 2013 → 2016 est surtout un artefact de collecte : PubMed n'enregistre l'affiliation de tous
   les auteurs que depuis 2014 (avant : premier auteur seulement). »

Valeurs attendues : **2013 : 0,2 % → 2016 : 24,6 %**.
Ne mettez **jamais** ces deux mesures sur un même graphique à deux axes Y : ce sont deux échelles différentes.

**Visuel 3 — Taille des équipes (histogramme)**

1. Vérification préalable : dans la vue **Table**, colonne `fact_article[Taille équipe]` →
   **Outils de colonne → Trier par colonne → Taille équipe ordre** (sinon l'ordre serait 1, 11+, 2-3…).
2. G1 → *Histogramme groupé*. G2 : `fact_article[Taille équipe]` → **Axe X** ; `Articles` → **Axe Y**.
3. G7 : **…** → **Trier l'axe** → **Taille équipe** → **Tri croissant**.
4. G3, titre : « La plupart des articles ont entre 4 et 10 auteurs ».

Valeurs attendues : **1 : 88 · 2-3 : 660 · 4-6 : 1 250 · 7-10 : 1 309 · 11+ : 671**
(plus une petite barre « 0 » : 6 articles sans auteur ; laissez-la ou excluez-la dans le volet Filtres).

**Visuel 4 — Pays les plus ouverts à l'international (barres, drill-across)**

1. G1 → *Graphique à barres groupées*.
2. G2 : `vue_country_author[author_country]` → **Axe Y** ; `% international (filtres auteurs)` → **Axe X**.
3. G4 : exclure « Unknown ».
4. Filtre sur une mesure : volet **Filtres** → faites glisser la mesure `Articles signés` dans *Filtres sur ce visuel* →
   *Afficher les éléments lorsque la valeur* : **est supérieur ou égal à** → **30** → **Appliquer le filtre**.
   (On ignore les pays avec trop peu d'articles, où un pourcentage n'a pas de sens.)
5. G7 décroissant. G3, titre : « Les petits pays européens collaborent le plus ».

Valeurs attendues : **Suisse 57,1 % · Belgique 54,9 % · Autriche 48,9 %** en tête.

Les paires de pays et de co-auteurs (requêtes 3.3 et 3.5 de [03_collaborations.sql](../sql/analysis/03_collaborations.sql))
restent en SQL : elles sont montrées sous forme de tableau dans la présentation.

---

### 7.4 — Page « Thématiques MeSH »

Nouvelle page (G10) : **Thématiques MeSH**.

**Visuel 1 — Segment de recherche MeSH**

1. G1 → *Segment*. G2 : `dim_mesh[descriptor_name]` → **Champ**.
2. Pinceau → **Visuel** → **Paramètres du segment** → **Style : Liste déroulante** ;
   puis **…** du segment → **Rechercher** (ajoute une barre de recherche).
3. Placez-le en haut à droite.

**Visuel 2 — Top 15 des sujets majeurs (barres)**

1. G1 → *Graphique à barres groupées*. G2 : `descriptor_name` → **Axe Y** ; `Articles (sujet majeur)` → **Axe X**.
2. G5 : Top **15** de `descriptor_name` par `Articles (sujet majeur)`. G7 décroissant.
3. G3, titre : « Le cancer de la prostate domine les sujets majeurs ».

Valeurs attendues : **Prostatic Neoplasms 1 746 · Neoplasms 209 · Prostate 187**.

**Visuel 3 — Évolution d'un sujet (courbe)**

1. G1 → *Graphique en courbes*. G2 : `pub_year` → **Axe X** ; `Articles (sujet majeur)` → **Axe Y**.
2. G3, titre : « Évolution du sujet sélectionné ».
3. Test : choisissez « Prostatic Neoplasms » dans le segment → la courbe se met à jour.

**Visuel 4 — Top 15 des mots-clés (barres)**

1. G1 → *Graphique à barres groupées*. G2 : `dim_keyword[keyword_display]` → **Axe Y** ; `Articles` → **Axe X**.
2. G5 : Top **15** de `keyword_display` par `Articles`. G7 décroissant.

Valeur attendue en tête : **prostate cancer 1 033**.

**Visuel 5 — Pays des auteurs pour le sujet choisi (barres, drill-across)**

1. G1 → *Graphique à barres groupées*. G2 : `author_country` → **Axe Y** ; `Articles signés (filtres articles)` → **Axe X**.
2. G4 : exclure « Unknown ». G5 : Top **10**. G7 décroissant.
3. G3, titre : « Qui publie sur ce sujet ? ».

Test : segment = **Prostatic Neoplasms** → **États-Unis 606 · Chine 152 · Allemagne 99**.

Comment ça marche (à expliquer à l'oral) : le segment MeSH filtre `fact_article` à travers la table de liaison ;
la mesure transmet la liste des PMID à `fact_authorship` avec `TREATAS` ; `fact_authorship` donne les pays d'auteurs.
Les deux faits ne sont jamais reliés directement.

**Visuel 6 — Carte** `Articles` : sans filtre, **3 984**.

**Démonstration du double comptage (facultative, pour le jury)**

1. G1 → *Tableau* avec `descriptor_name` et `Articles`.
2. Les lignes additionnées font **36 238**, mais la ligne **Total** affiche **3 984** : Power BI recompte les articles
   distincts au lieu d'additionner les lignes, car un article a plusieurs MeSH.
3. Ajoutez un filtre `descriptor_name` → **Filtrage avancé** → **n'est pas vide** : le total devient **2 642**
   (articles ayant au moins un MeSH), comme dans la requête SQL.

---

### 7.5 — Page « Qualité des données »

Nouvelle page (G10) : **Qualité des données**. C'est la page « data engineering » : elle montre que chaque
chargement est contrôlé.

**Visuel 1 — 3 cartes** : `Fichiers`, `Contrôles réussis`, `Contrôles`.
Valeurs attendues : **4 036 · 18 · 18**.

**Visuel 2 — Statut des fichiers (barres)**

1. G1 → *Graphique à barres groupées*. G2 : `vue_file_log_last_run[status]` → **Axe Y** ; `Fichiers` → **Axe X**.
2. G3, titre : « 96 % des fichiers sont valides, 50 sont mis en quarantaine ».

Valeurs attendues : **valid 3 883 · repaired 103 · quarantined 50**.

**Visuel 3 — Tableau des 18 contrôles qualité, coloré**

1. Créez d'abord la mesure `Couleur résultat` (fin de [measures.dax](measures.dax)) dans la table `vue_dq_last_run`
   (même méthode qu'à l'étape 5).
2. G1 → *Tableau*. G2 : `check_name`, `layer`, `expected`, `actual`, `result`.
3. Dans l'emplacement **Colonnes**, cliquez sur la petite flèche à droite de `result` →
   **Mise en forme conditionnelle** → **Couleur d'arrière-plan**.
4. *Style de mise en forme* : **Valeur du champ** → *Sur quel champ* : `Couleur résultat` → **OK**.
   Les cellules PASS deviennent vert pâle (et FAIL rouge pâle, s'il y en avait).
5. G3, titre : « 18 contrôles sur 18 réussis au dernier chargement ».

**Visuel 4 — Précision des dates (barres)**

1. G1 → *Graphique à barres groupées*. G2 : `dim_article_status[date_precision]` → **Axe Y** ; `Articles` → **Axe X**.
2. G3, titre : « 81 % des dates de publication n'ont pas de jour ».

Valeurs attendues : **month 2 432 · year 794 · day 750 · season 8**.

**Visuel 5 — Carte** `Couverture pays` : **98,2 %**.

---

## Étape 8 — Contrôle final (10 min)

Faites ces tests dans l'ordre. Chaque ligne indique quoi faire et quoi voir. Si un test échoue, la colonne
« Si ce n'est pas le cas » indique où regarder.

| # | Action | Résultat attendu | Si ce n'est pas le cas |
|---|---|---|---|
| 1 | Page **Vue d'ensemble**, aucun segment sélectionné | Cartes : 3 984 · 1 073 · 23 365 · 7,4 · 10,5 % | Un segment est actif (cliquez sur l'icône **gomme** en haut du segment) ; ou mesure mal recopiée (étape 5) |
| 2 | Segment `pub_year` = **2015** | `Articles` = **1 475** | Le segment n'est pas sur `vue_date_publication[pub_year]` |
| 3 | Gardez 2015, allez sur les pages 2, 3 et 4 | Le segment montre **2015** sélectionné, les visuels ont changé | Segments non synchronisés : **Affichage → Synchroniser les segments** |
| 4 | Page 2 avec 2015 actif | La carte du monde change aussi | Relation 6 manquante : `fact_authorship[pub_date_key]` → `vue_date_publication` (étape 4) |
| 5 | Retirez le filtre 2015. Page 4, segment MeSH = **Prostatic Neoplasms** | Pays d'auteurs : **États-Unis 606** | Mauvaise mesure : il faut `Articles signés (filtres articles)` |
| 6 | Vue **Modèle** → **Gérer les relations** | **17** relations actives ; aucune entre `fact_article` et `fact_authorship` ; 3 seulement en « Les deux » | Corriger d'après le tableau de l'étape 4 |
| 7 | Parcourez tous les visuels de pays | « Unknown » n'apparaît nulle part | Appliquer G4 sur le visuel concerné |
| 8 | Avant d'enregistrer : retirez tous les filtres de segments | Les pages s'ouvrent sans filtre | Gomme sur chaque segment |

## Étape 9 — Livrables pour GitHub et la soutenance (15 min)

**9.1 — Enregistrer le fichier Power BI**

**Fichier → Enregistrer sous** → **Parcourir cet appareil** → dossier
`Data_warehouse_version3\powerbi` → nom **`PubMed_DWH`** → **Enregistrer**. Le fichier `PubMed_DWH.pbix` est créé.

**9.2 — Exporter en PDF** (lisible sans Power BI par le professeur et les recruteurs)

1. **Fichier → Exporter → Exporter au format PDF**.
2. Power BI génère le PDF (toutes les pages) et l'ouvre automatiquement dans votre lecteur PDF.
3. Dans le lecteur : **Fichier → Enregistrer sous** → `Data_warehouse_version3\powerbi\PubMed_DWH.pdf`.

**9.3 — Captures d'écran pour le README et la présentation**

Pour chaque page, puis pour la vue Modèle :

1. Affichez la page. Ruban **Affichage** → *Ajuster à la page* pour la voir en entier ;
   fermez éventuellement les volets de droite (flèche **>** en haut de chaque volet) pour agrandir.
2. **Windows + Maj + S** → mode rectangle → sélectionnez **seulement la page** (sans les menus de Power BI).
3. La capture est copiée : ouvrez **Paint** → **Ctrl + V** → **Fichier → Enregistrer sous → Image PNG**.
4. Enregistrez dans `Data_warehouse_version3\docs\img\` avec ces noms exacts (le README les attend) :

| Page | Nom du fichier |
|---|---|
| Vue d'ensemble | `dashboard_overview.png` |
| Auteurs & institutions | `dashboard_authors.png` |
| Collaborations | `dashboard_collaborations.png` |
| Thématiques MeSH | `dashboard_mesh.png` |
| Qualité des données | `dashboard_quality.png` |
| Vue Modèle | `powerbi_model.png` (déjà fait) |

**9.4 — Prévenez-moi** : j'activerai les images dans le README et j'ajouterai la capture
« Vue d'ensemble » à la diapositive « Tableau de bord » de la présentation.

Pour mettre à jour après un nouveau chargement : `python -m pubmed_dwh.pipeline` puis **Accueil → Actualiser** dans Power BI.
