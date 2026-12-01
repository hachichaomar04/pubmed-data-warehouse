"""Build the oral-defence PDF: Justification_Architecture_DWH_PubMed.pdf

Usage:
    python scripts/build_justification_pdf.py [output.pdf]

Requires: reportlab (pip install reportlab). Uses Windows Arial/Consolas fonts
when available (full French + arrows support), falls back to Helvetica/Courier.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted,
    SimpleDocTemplate, Spacer, Table, TableStyle,
)

# --------------------------------------------------------------------------- fonts
FONT_DIR = Path("C:/Windows/Fonts")
try:
    pdfmetrics.registerFont(TTFont("Body", str(FONT_DIR / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(FONT_DIR / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Italic", str(FONT_DIR / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", str(FONT_DIR / "consola.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-Bold")
    BODY, BOLD, ITALIC, MONO = "Body", "Body-Bold", "Body-Italic", "Mono"
except Exception:  # non-Windows fallback
    BODY, BOLD, ITALIC, MONO = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Courier"

# --------------------------------------------------------------------------- palette
NAVY = colors.HexColor("#1f3a5f")
BLUE = colors.HexColor("#0a58ca")
BLUE_BG = colors.HexColor("#e7f1ff")
GREEN = colors.HexColor("#146c43")
GREEN_BG = colors.HexColor("#d1e7dd")
RED = colors.HexColor("#b02a37")
RED_BG = colors.HexColor("#f8d7da")
AMBER = colors.HexColor("#997404")
AMBER_BG = colors.HexColor("#fff3cd")
GREY = colors.HexColor("#6c757d")
GREY_BG = colors.HexColor("#f3f4f6")
BORDER = colors.HexColor("#c9d1d9")
DIMBLUE_BG = colors.HexColor("#cfe2ff")

# --------------------------------------------------------------------------- styles
S = {
    "body": ParagraphStyle("body", fontName=BODY, fontSize=9.6, leading=13.4, spaceAfter=5, alignment=TA_LEFT),
    "h1": ParagraphStyle("h1", fontName=BOLD, fontSize=16, leading=20, textColor=NAVY, spaceBefore=6, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName=BOLD, fontSize=12, leading=15, textColor=BLUE, spaceBefore=10, spaceAfter=5),
    "cell": ParagraphStyle("cell", fontName=BODY, fontSize=8.6, leading=11),
    "cellb": ParagraphStyle("cellb", fontName=BOLD, fontSize=8.6, leading=11, textColor=colors.white),
    "box": ParagraphStyle("box", fontName=BODY, fontSize=9, leading=12.4, spaceAfter=2),
    "boxt": ParagraphStyle("boxt", fontName=BOLD, fontSize=9.6, leading=12.4, spaceAfter=3),
    "code": ParagraphStyle("code", fontName=MONO, fontSize=7.9, leading=10.2),
    "caption": ParagraphStyle("caption", fontName=ITALIC, fontSize=8.4, leading=11, textColor=GREY, alignment=TA_CENTER, spaceAfter=8),
    "title": ParagraphStyle("title", fontName=BOLD, fontSize=24, leading=30, textColor=colors.white),
    "subtitle": ParagraphStyle("subtitle", fontName=BODY, fontSize=12.5, leading=17, textColor=colors.white),
}


def P(text: str, style: str = "body") -> Paragraph:
    return Paragraph(text, S[style])


def bullets(items: list[str]) -> list[Paragraph]:
    return [Paragraph(f"•&nbsp;&nbsp;{t}", ParagraphStyle("b", parent=S["body"], leftIndent=12, firstLineIndent=-9, spaceAfter=3)) for t in items]


def table(rows: list[list[str]], widths: list[float], header_bg=NAVY, zebra=True) -> Table:
    data = [[P(c, "cellb") for c in rows[0]]] + [[P(c, "cell") for c in r] for r in rows[1:]]
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if zebra:
        for i in range(1, len(data)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), GREY_BG))
    t.setStyle(TableStyle(style))
    return t


def box(title: str, content: list, kind: str = "info") -> Table:
    fg, bg = {"info": (BLUE, BLUE_BG), "ok": (GREEN, GREEN_BG), "warn": (AMBER, AMBER_BG),
              "bad": (RED, RED_BG)}[kind]
    flow = [Paragraph(title, ParagraphStyle("bt", parent=S["boxt"], textColor=fg))]
    for c in content:
        flow.append(Paragraph(c, S["box"]) if isinstance(c, str) else c)
    t = Table([[flow]], colWidths=[17 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, fg),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def code(text: str, width: float = 17 * cm) -> Table:
    t = Table([[Preformatted(text.strip("\n"), S["code"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f8fa")),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def sp(h: float = 6) -> Spacer:
    return Spacer(1, h)


# --------------------------------------------------------------------------- diagram
def schema_drawing() -> Drawing:
    """Revised fact constellation (V1 after the architectural corrections)."""
    W, H = 482, 330
    d = Drawing(W, H)

    def node(x, y, w, h, label, fill, stroke, sub=None, dashed=False, bold=False):
        r = Rect(x, y, w, h, rx=4, ry=4, fillColor=fill, strokeColor=stroke, strokeWidth=1.4 if bold else 1)
        if dashed:
            r.strokeDashArray = [3, 2]
        d.add(r)
        lines = label.split("\n")
        n = len(lines) + (1 if sub else 0)
        top = y + h / 2 + (n - 1) * 5.2
        for i, ln in enumerate(lines):
            d.add(String(x + w / 2, top - i * 10.4 - 3, ln, fontName=BOLD if bold else BODY, fontSize=8.2, textAnchor="middle"))
        if sub:
            d.add(String(x + w / 2, top - len(lines) * 10.4 - 3, sub, fontName=ITALIC, fontSize=6.8, textAnchor="middle", fillColor=GREY))
        return (x, y, w, h)

    def link(a, b, label=None, dashed=False, color=colors.HexColor("#555555"), side=("r", "l"), dy=0):
        def anchor(box, s):
            x, y, w, h = box
            return {"r": (x + w, y + h / 2), "l": (x, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[s]
        (x1, y1), (x2, y2) = anchor(a, side[0]), anchor(b, side[1])
        ln = Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=0.9)
        if dashed:
            ln.strokeDashArray = [3, 2]
        d.add(ln)
        if label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 + dy
            d.add(Rect(mx - len(label) * 1.75 - 2, my - 3, len(label) * 3.5 + 4, 9, fillColor=colors.white, strokeColor=None))
            d.add(String(mx, my, label, fontName=BODY, fontSize=6.4, textAnchor="middle", fillColor=GREY))

    # facts
    fa = node(10, 150, 118, 44, "fact_article", RED_BG, RED, "grain : 1 article", bold=True)
    fau = node(354, 150, 118, 44, "fact_authorship", RED_BG, RED, "grain : 1 auteur × 1 article", bold=True)
    # shared dims
    dt = node(190, 280, 102, 28, "dim_date", GREEN_BG, GREEN, "partagée · 2 rôles")
    jr = node(190, 205, 102, 28, "dim_journal", GREEN_BG, GREEN, "partagée")
    co = node(190, 92, 102, 28, "dim_country", GREEN_BG, GREEN, "référentiel · 2 rôles")
    # fact_article only
    la = node(10, 250, 118, 24, "dim_language", DIMBLUE_BG, BLUE)
    st = node(10, 288, 118, 24, "dim_article_status", DIMBLUE_BG, BLUE)
    br = node(4, 64, 130, 46, "bridge_article_mesh\nbridge_article_keyword\nbridge_article_publication_type", GREY_BG, GREY, dashed=True)
    bd = node(10, 6, 118, 40, "dim_mesh\ndim_keyword\ndim_publication_type", DIMBLUE_BG, BLUE)
    # fact_authorship only
    au = node(354, 250, 118, 24, "dim_author", DIMBLUE_BG, BLUE)
    af = node(354, 64, 118, 28, "dim_affiliation", DIMBLUE_BG, BLUE, "porte country_key")

    link(dt, fa, "pub_date + created_date", side=("l", "t"))
    link(dt, fau, "pub_date_key", side=("r", "t"))
    link(jr, fa, "journal_key", side=("l", "r"), dy=4)
    link(jr, fau, "journal_key", side=("r", "l"), dy=4)
    link(la, fa, None, side=("b", "t"))
    link(st, la, None, side=("b", "t"))
    link(au, fau, "author_key", side=("b", "t"))
    link(af, fau, "affiliation_key", side=("t", "b"))
    link(fa, br, "article_key", side=("b", "t"))
    link(br, bd, None, side=("b", "t"))
    link(co, jr, "flocon : pays de la revue", dashed=True, side=("t", "b"), color=GREEN, dy=-28)
    link(co, af, "flocon : pays de l'auteur", dashed=True, side=("r", "l"), color=GREEN, dy=14)

    # removed fact-to-fact link (drawn last, with a white label background)
    y = 172
    d.add(Line(130, y, 352, y, strokeColor=RED, strokeWidth=1, strokeDashArray=[2, 3]))
    d.add(Line(236, y - 6, 248, y + 6, strokeColor=RED, strokeWidth=1.6))
    d.add(Line(236, y + 6, 248, y - 6, strokeColor=RED, strokeWidth=1.6))
    d.add(Rect(190, y - 26, 104, 18, fillColor=colors.white, strokeColor=None))
    d.add(String(242, y - 15, "aucun lien direct entre faits", fontName=BOLD, fontSize=6.8, textAnchor="middle", fillColor=RED))
    d.add(String(242, y - 23, "(pmid = dimension dégénérée)", fontName=BODY, fontSize=6.4, textAnchor="middle", fillColor=RED))
    return d


def legend() -> Table:
    items = [(RED_BG, RED, "Table de faits"), (GREEN_BG, GREEN, "Dimension partagée / référentiel"),
             (DIMBLUE_BG, BLUE, "Dimension propre à un fait"), (GREY_BG, GREY, "Table de liaison (bridge)")]
    cells = []
    for bg, fg, label in items:
        sw = Table([[""]], colWidths=[9], rowHeights=[9])
        sw.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 1, fg)]))
        cells += [sw, P(label, "cell")]
    t = Table([cells], colWidths=[12, 70, 12, 130, 12, 105, 12, 110])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
    return t


# --------------------------------------------------------------------------- page decor
def on_page(canvas, doc):
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(2 * cm, A4[1] - 1.45 * cm, A4[0] - 2 * cm, A4[1] - 1.45 * cm)
        canvas.setFont(BODY, 7.8)
        canvas.setFillColor(GREY)
        canvas.drawString(2 * cm, A4[1] - 1.25 * cm, "Justification de l'architecture — Data Warehouse PubMed")
        canvas.drawRightString(A4[0] - 2 * cm, A4[1] - 1.25 * cm, "Soutenance · Module Data Warehouse / BI")
    canvas.setFont(BODY, 7.8)
    canvas.setFillColor(GREY)
    canvas.drawCentredString(A4[0] / 2, 1.1 * cm, f"Page {doc.page}")
    canvas.restoreState()


# --------------------------------------------------------------------------- content
def build(out: Path) -> None:
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=1.8 * cm,
                            title="Justification de l'architecture — DWH PubMed",
                            author="Projet Data Warehouse PubMed", subject="Soutenance orale")
    f: list = []

    # ---------------- cover
    cover = Table([[[
        P("Justification de l'architecture", "title"),
        P("Data Warehouse des publications PubMed", "title"),
        sp(8),
        P("Document de synthèse pour la soutenance orale — choix de modélisation, "
          "corrections architecturales, vigilance ETL et fiche questions / réponses du jury.", "subtitle"),
    ]]], colWidths=[17 * cm])
    cover.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 18),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 18), ("TOPPADDING", (0, 0), (-1, -1), 22),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 22)]))
    f += [sp(10), cover, sp(16)]

    f.append(P("Le projet en chiffres", "h2"))
    f.append(table([
        ["Élément", "Valeur", "Commentaire"],
        ["Fichiers sources", "4 036 fichiers XML (53,8 Mo)", "Format PubMed / MEDLINE, UTF-8 avec BOM"],
        ["Fichiers défectueux", "153 (3,8 %)", "103 réparés par règles déterministes, 50 mis en quarantaine"],
        ["Articles chargés", "3 984 articles distincts", "Dédoublonnés sur le PMID (31 doublons strictement identiques)"],
        ["Signatures d'auteurs", "≈ 29 000", "28 640 auteurs personnes + 71 auteurs collectifs (fichiers valides)"],
        ["Modèle", "2 faits · 10 dimensions · 3 tables de liaison", "Constellation + flocons ciblés + vues de rôle"],
        ["Pile technique (V1)", "Python, PostgreSQL, SQL, Docker, Metabase", "Couches staging → core → mart, audit dans meta"],
    ], [4 * cm, 5.4 * cm, 7.6 * cm]))
    f.append(sp(10))
    f.append(P("Sommaire", "h2"))
    f += bullets([
        "<b>1.</b> Justification des choix de modélisation — architecture hybride",
        "<b>2.</b> Points d'amélioration apportés au schéma initial — critique et optimisation",
        "<b>3.</b> Points de vigilance lors de l'ETL (parsing XML) et du requêtage",
        "<b>4.</b> Fiche mémo « Questions / Réponses jury »",
    ])
    f.append(sp(8))
    f.append(box("Message clé à faire passer au jury", [
        "Le modèle n'est pas « une étoile par défaut » : chaque écart au schéma en étoile pur "
        "(deuxième table de faits, flocon, vues de rôle, tables de liaison) répond à une "
        "<b>contrainte réelle des données PubMed</b> mesurée lors du profilage, et chacun "
        "protège l'exactitude des agrégations dans l'outil de BI."], "ok"))
    f.append(PageBreak())

    # ---------------- section 1
    f.append(P("1. Justification des choix de modélisation (architecture hybride)", "h1"))
    f.append(P("Le modèle combine quatre techniques de Kimball. Le schéma ci-dessous montre la version "
               "finale, après les corrections de la section 2."))
    f.append(sp(4))
    f.append(schema_drawing())
    f.append(legend())
    f.append(P("Figure 1 — Constellation de faits de l'entrepôt PubMed (version corrigée)", "caption"))

    # 1.1
    f.append(P("1.1 Schéma en constellation : deux tables de faits, deux grains", "h2"))
    f.append(P("Le <b>grain</b> est la question fondamentale de la modélisation dimensionnelle : que représente "
               "<i>une</i> ligne de la table de faits ? Les données PubMed contiennent deux processus de "
               "nature différente, qu'on ne peut pas ranger dans la même table sans fausser les calculs."))
    f.append(table([
        ["Table de faits", "Grain (1 ligne =)", "Questions servies", "Volume"],
        ["<b>fact_article</b>", "un article (PMID)", "Volumes, tendances, revues, langues, types de publication, MeSH", "≈ 3 984 lignes"],
        ["<b>fact_authorship</b>", "la participation d'un auteur à un article", "Productivité des auteurs, institutions, pays, collaborations", "≈ 29 000 lignes"],
    ], [3.3 * cm, 4 * cm, 7 * cm, 2.7 * cm]))
    f.append(sp(4))
    f.append(P("<b>Pourquoi pas une seule table ?</b>"))
    f += bullets([
        "Au grain <i>article</i>, on ne peut pas analyser les auteurs : un article a en moyenne 7,4 auteurs.",
        "Au grain <i>auteur</i>, chaque mesure d'article (nombre de MeSH, longueur du résumé…) serait répétée "
        "autant de fois qu'il y a d'auteurs : <font name='%s'>SUM(nb_mesh)</font> serait multiplié par 7 en moyenne." % MONO,
    ])
    f.append(P("Les deux faits partagent des <b>dimensions conformes</b> : <font name='%s'>dim_date</font> et "
               "<font name='%s'>dim_journal</font> sont définies une seule fois et utilisées à l'identique par les deux. "
               "On peut donc filtrer « revue = <i>European Urology</i>, année = 2015 » et obtenir, avec le même filtre, "
               "le nombre d'articles et le nombre d'auteurs distincts." % (MONO, MONO)))

    # 1.2
    f.append(CondPageBreak(6 * cm))
    f.append(P("1.2 Flocon de neige ciblé : normaliser les référentiels", "h2"))
    f.append(P("Kimball recommande en général des dimensions dénormalisées (étoile). Le modèle fait une exception "
               "<b>ciblée</b> (une dimension annexe, ou <i>outrigger</i>) pour le pays, qui est un référentiel "
               "partagé par deux dimensions :"))
    f.append(table([
        ["Relation", "Hiérarchie naturelle", "Pourquoi normaliser"],
        ["dim_journal → dim_country", "Revue → pays d'édition", "Le pays est un attribut de la revue, pas de l'article."],
        ["dim_affiliation → dim_country", "Affiliation → pays de l'établissement", "Le pays découle de l'adresse de l'établissement. "
         "Sans normalisation, nom, ISO et continent seraient répétés dans ≈ 15 000 affiliations."],
    ], [4.2 * cm, 4.6 * cm, 8.2 * cm]))
    f.append(sp(4))
    f.append(P("<b>Bénéfices :</b> un seul point de correction pour les 659 variantes brutes de pays "
               "(« USA », « United States », « New York »… → <i>United States</i>), aucune incohérence possible "
               "entre deux copies du même pays, et des dimensions plus légères. <b>Coût :</b> une jointure "
               "supplémentaire, négligeable car <font name='%s'>dim_country</font> compte environ 250 lignes." % MONO))
    f.append(box("Précision à donner si le jury demande : dim_author et dim_affiliation", [
        "Au sens strict, ce n'est pas un flocon : ce sont <b>deux dimensions indépendantes</b> reliées chacune "
        "à <font name='%s'>fact_authorship</font>. On ne fusionne pas l'affiliation dans l'auteur parce qu'un même "
        "chercheur change d'établissement : <i>Firas Abdollah</i> apparaît avec une affiliation en Italie puis aux "
        "États-Unis. L'affiliation est donc une propriété de la <b>signature</b> (le fait), pas de la personne. "
        "Les séparer évite aussi de répéter le long texte d'affiliation pour chaque auteur." % MONO], "info"))

    # 1.3
    f.append(CondPageBreak(7 * cm))
    f.append(P("1.3 Dimensions à rôles multiples (role-playing) exposées par des vues", "h2"))
    f.append(P("Une même dimension physique peut jouer plusieurs rôles. <font name='%s'>fact_article</font> "
               "référence deux fois <font name='%s'>dim_date</font> : <font name='%s'>pub_date_key</font> (date de "
               "publication) et <font name='%s'>created_date_key</font> (date d'entrée dans PubMed). De même, "
               "<font name='%s'>dim_country</font> joue le rôle de « pays de la revue » et de « pays de l'auteur »."
               % (MONO, MONO, MONO, MONO, MONO)))
    f.append(P("On ne duplique pas les tables : on crée une <b>vue SQL par rôle</b>, avec des colonnes renommées. "
               "L'outil de BI voit des tables distinctes, sans stockage supplémentaire ni travail ETL en plus."))
    f.append(code("""
-- Rôles de dim_date
CREATE VIEW mart.vue_date_publication AS
SELECT date_key AS pub_date_key, year AS pub_year, quarter AS pub_quarter,
       month AS pub_month, is_month_known AS pub_month_known
FROM   mart.dim_date;

CREATE VIEW mart.vue_date_creation AS
SELECT date_key AS created_date_key, year AS created_year, month AS created_month
FROM   mart.dim_date;

-- Rôles de dim_country
CREATE VIEW mart.vue_country_journal AS
SELECT country_key AS journal_country_key, country_name AS journal_country,
       continent AS journal_continent
FROM   mart.dim_country;

CREATE VIEW mart.vue_country_author AS
SELECT country_key AS author_country_key, country_name AS author_country,
       continent AS author_continent
FROM   mart.dim_country;
"""))
    f.append(sp(4))
    f.append(table([
        ["Option", "Stockage", "ETL", "Risque d'incohérence", "Verdict"],
        ["Une table physique par rôle", "×2", "2 chargements", "Oui (copies divergentes)", "Rejetée"],
        ["Une table + jointures ambiguës", "×1", "1 chargement", "Filtres ambigus en BI", "Rejetée"],
        ["<b>Une table + une vue par rôle</b>", "×1", "1 chargement", "Non (une seule source)", "<b>Retenue</b>"],
    ], [5 * cm, 2 * cm, 2.6 * cm, 4.6 * cm, 2.8 * cm]))

    # 1.4
    f.append(CondPageBreak(7 * cm))
    f.append(P("1.4 Tables de liaison (bridge tables) pour les relations plusieurs-à-plusieurs", "h2"))
    f.append(P("Dans le XML, certaines balises se répètent dans un même article : "
               "<font name='%s'>&lt;MeshHeading&gt;</font> (9,2 en moyenne, jusqu'à 33), "
               "<font name='%s'>&lt;Keyword&gt;</font>, <font name='%s'>&lt;PublicationType&gt;</font>. "
               "Ce sont des relations N-N : un article a plusieurs MeSH, un MeSH concerne plusieurs articles."
               % (MONO, MONO, MONO)))
    f.append(P("<b>Ce qu'il ne faut pas faire :</b> mettre <font name='%s'>mesh_key</font> dans "
               "<font name='%s'>fact_article</font>. Un article avec 10 MeSH deviendrait 10 lignes ; son "
               "<font name='%s'>nb_authors = 6</font> serait additionné 10 fois (60 au lieu de 6) et "
               "<font name='%s'>COUNT(*)</font> compterait 10 articles au lieu d'un." % (MONO, MONO, MONO, MONO)))
    f.append(table([
        ["Table de liaison", "Grain", "Colonnes", "Analyses permises"],
        ["bridge_article_mesh", "article × descripteur MeSH", "article_key, mesh_key, is_major_topic, nb_qualifiers", "Thématiques dominantes et émergentes"],
        ["bridge_article_keyword", "article × mot-clé normalisé", "article_key, keyword_key", "Complément aux MeSH (33 % d'articles sans MeSH)"],
        ["bridge_article_publication_type", "article × type de publication", "article_key, publication_type_key", "Part des essais cliniques, revues, travaux financés"],
    ], [5.1 * cm, 3.3 * cm, 4.5 * cm, 4.1 * cm]))
    f.append(sp(4))
    f.append(box("À retenir", [
        "La table de faits garde son grain (1 ligne = 1 article) ; la liaison N-N est isolée dans une table "
        "étroite. Les agrégations sur <font name='%s'>fact_article</font> restent exactes tant qu'on ne passe pas "
        "par la table de liaison ; quand on y passe, on compte avec <font name='%s'>COUNT(DISTINCT article_key)</font> "
        "(section 3.2)." % (MONO, MONO)], "ok"))
    f.append(CondPageBreak(10 * cm))

    # ---------------- section 2
    f.append(P("2. Points d'amélioration apportés au schéma initial", "h1"))
    f.append(P("La première version du modèle était fonctionnelle mais présentait trois défauts qui auraient "
               "posé problème dans un outil de BI. Voici chaque défaut, sa correction et sa justification."))
    f.append(table([
        ["#", "Schéma initial", "Schéma corrigé", "Gain"],
        ["1", "fact_authorship.article_key → fact_article (lien direct entre faits)",
         "Pas de lien entre faits ; pmid conservé comme dimension dégénérée", "Plus d'effet d'éventail ni de produit cartésien"],
        ["2", "country_key porté par fact_authorship", "country_key porté par dim_affiliation (flocon)", "Hiérarchie Auteur → Affiliation → Pays respectée"],
        ["3", "dim_date et dim_country atteintes par plusieurs chemins", "Une vue SQL par rôle", "Aucune ambiguïté de filtrage"],
    ], [0.7 * cm, 5.4 * cm, 5.6 * cm, 5.3 * cm]))

    # 2.1
    f.append(P("2.1 Suppression du lien direct entre fact_article et fact_authorship", "h2"))
    f.append(P("<b>Le problème.</b> Relier deux tables de faits de grains différents crée un <b>effet d'éventail</b> "
               "(<i>fan trap</i>) : chaque ligne de <font name='%s'>fact_article</font> est dupliquée autant de fois "
               "qu'elle a d'auteurs. Si l'on ajoute ensuite une table de liaison, les deux multiplications se "
               "combinent en <b>produit cartésien</b> : 6 auteurs × 10 MeSH = 60 lignes pour un seul article." % MONO))
    f.append(code("""
-- FAUX : jointure directe entre faits -> nb_mesh compté une fois par auteur
SELECT SUM(a.nb_mesh)
FROM   mart.fact_article a
JOIN   mart.fact_authorship s ON s.pmid = a.pmid;     -- 6 auteurs -> nb_mesh x 6
"""))
    f.append(P("<b>La correction.</b> On applique la technique de Kimball du <b>drill-across</b> : chaque fait est agrégé "
               "<i>séparément</i> au niveau d'une dimension conforme, puis on assemble les résultats."))
    f.append(code("""
-- JUSTE : drill-across sur la dimension conforme dim_journal
WITH articles AS (SELECT journal_key, COUNT(*) AS nb_articles
                  FROM mart.fact_article GROUP BY journal_key),
     auteurs  AS (SELECT journal_key, COUNT(DISTINCT author_key) AS nb_auteurs
                  FROM mart.fact_authorship GROUP BY journal_key)
SELECT j.title, ar.nb_articles, au.nb_auteurs
FROM   mart.dim_journal j
JOIN   articles ar USING (journal_key)
LEFT JOIN auteurs au USING (journal_key)
ORDER  BY ar.nb_articles DESC;
"""))
    f.append(P("Le <font name='%s'>pmid</font> est conservé dans <font name='%s'>fact_authorship</font> comme "
               "<b>dimension dégénérée</b> : un identifiant sans table de dimension, qui sert à regrouper les "
               "signatures d'un même article (paires de co-auteurs, taille des équipes) et à tracer la donnée "
               "jusqu'au fichier XML. Il n'est <b>pas</b> déclaré comme relation dans l'outil de BI." % (MONO, MONO)))

    # 2.2
    f.append(CondPageBreak(6 * cm))
    f.append(P("2.2 Rattachement du pays de l'auteur à dim_affiliation (flocon)", "h2"))
    f.append(P("Dans PubMed, le pays n'est jamais une propriété directe de l'auteur : il est <b>extrait du texte "
               "de l'affiliation</b> (« … University of Texas, Dallas, TX, <b>USA</b>. »). La hiérarchie naturelle est :"))
    f.append(table([["Auteur  →  signe avec une  →  Affiliation  →  située dans un  →  Pays"]], [17 * cm], header_bg=GREEN, zebra=False))
    f.append(sp(4))
    f += bullets([
        "<b>Cohérence :</b> le pays ne peut plus contredire l'affiliation, puisqu'il en découle par construction.",
        "<b>Fait plus léger :</b> une clé de moins sur ≈ 29 000 lignes.",
        "<b>Cas sans affiliation (≈ 46 %% des signatures) :</b> <font name='%s'>affiliation_key = -1</font> → membre "
        "« Unknown », dont le pays est lui-même « Unknown ». Aucune clé NULL, aucune ligne perdue." % MONO,
        "<b>Mesures d'article inchangées :</b> <font name='%s'>nb_countries</font> et <font name='%s'>is_international</font> "
        "sont calculées pendant l'ETL et stockées dans <font name='%s'>fact_article</font>." % (MONO, MONO, MONO),
    ])

    # 2.3
    f.append(CondPageBreak(7 * cm))
    f.append(P("2.3 Résolution des boucles relationnelles par des vues SQL", "h2"))
    f.append(P("Après la correction 2.2, <font name='%s'>dim_country</font> est atteignable depuis "
               "<font name='%s'>fact_authorship</font> par <b>deux chemins</b> :" % (MONO, MONO)))
    f.append(table([
        ["Chemin", "Signification"],
        ["fact_authorship → dim_journal → dim_country", "Pays d'édition de la revue"],
        ["fact_authorship → dim_affiliation → dim_country", "Pays de l'établissement de l'auteur"],
    ], [9 * cm, 8 * cm]))
    f.append(sp(4))
    f.append(P("Dans Power BI, Tableau ou Metabase, cette <b>boucle</b> rend le filtrage ambigu : un filtre "
               "« pays = France » doit-il porter sur la revue ou sur l'auteur ? Power BI refuse d'activer la "
               "deuxième relation (elle devient « inactive ») ; d'autres outils choisissent un chemin silencieusement. "
               "C'est la même chose pour <font name='%s'>dim_date</font> reliée deux fois à <font name='%s'>fact_article</font>."
               % (MONO, MONO)))
    f.append(P("<b>Solution :</b> dans la couche sémantique, chaque chemin pointe vers <b>sa propre vue</b> "
               "(<font name='%s'>vue_country_journal</font>, <font name='%s'>vue_country_author</font>, "
               "<font name='%s'>vue_date_publication</font>, <font name='%s'>vue_date_creation</font>). Le graphe des "
               "relations devient un arbre, sans boucle, et chaque filtre a un sens unique et explicite pour "
               "l'utilisateur métier (« Pays de l'auteur » ≠ « Pays de la revue »)." % (MONO, MONO, MONO, MONO)))
    f.append(box("Résultat des trois corrections", [
        "Chaque agrégation a un chemin de calcul <b>unique</b> : pas de double comptage, pas de relation inactive, "
        "pas de filtre ambigu. Le modèle peut être branché tel quel sur n'importe quel outil de BI."], "ok"))
    f.append(CondPageBreak(10 * cm))

    # ---------------- section 3
    f.append(P("3. Points de vigilance : ETL (parsing XML) et requêtage", "h1"))
    f.append(P("3.1 Dates PubMed partielles", "h2"))
    f.append(P("La balise <font name='%s'>&lt;PubDate&gt;</font> n'a pas de format unique. Mesure sur les 3 883 fichiers valides :" % MONO))
    f.append(table([
        ["Format rencontré", "Exemple XML", "Articles", "Part"],
        ["Année + mois", "&lt;Year&gt;2016&lt;/Year&gt;&lt;Month&gt;Feb&lt;/Month&gt;", "2 214", "57,0 %"],
        ["Année seule (dont saisons)", "&lt;Year&gt;2015&lt;/Year&gt; ou + &lt;Season&gt;Spring&lt;/Season&gt;", "782", "20,1 %"],
        ["Date complète", "&lt;Year&gt;…&lt;Month&gt;…&lt;Day&gt;12&lt;/Day&gt;", "717", "18,5 %"],
        ["Texte libre MedlineDate", "&lt;MedlineDate&gt;2015 Jul-Aug&lt;/MedlineDate&gt;", "170", "4,4 %"],
    ], [4.2 * cm, 8.3 * cm, 2.2 * cm, 2.3 * cm]))
    f.append(sp(4))
    f.append(P("<b>Règles appliquées dans l'ETL :</b>"))
    f += bullets([
        "Grain de <font name='%s'>dim_date</font> = le <b>mois</b> (<font name='%s'>date_key = AAAAMM</font>) : c'est la précision "
        "disponible pour 80 %% des articles. Le jour n'est jamais inventé." % (MONO, MONO),
        "Mois inconnu → membre « année seule » <font name='%s'>AAAA00</font> (ex. 201500) avec "
        "<font name='%s'>is_month_known = false</font>." % (MONO, MONO),
        "Mois en texte (<font name='%s'>Feb</font>) → numéro (2) ; <font name='%s'>MedlineDate</font> → année et premier mois "
        "par expression régulière (<i>2015 Jul-Aug</i> → 201507) ; saison → premier mois de la saison." % (MONO, MONO),
        "La précision est tracée dans <font name='%s'>date_precision</font> (<i>day / month / season / year</i>) : "
        "les analyses mensuelles filtrent sur <font name='%s'>is_month_known = true</font>, les analyses annuelles "
        "utilisent tous les articles." % (MONO, MONO),
    ])
    f.append(box("Autres pièges du parsing rencontrés dans ce jeu de données", [
        "• Tous les fichiers commencent par un <b>BOM UTF-8</b> → lecture en <font name='%s'>utf-8-sig</font>." % MONO,
        "• <b>153 fichiers mal formés</b> : balises inversées, fin de fichier abîmée, encodage cp1252, "
        "<font name='%s'>&lt;</font> non échappé → 103 réparés par 5 règles déterministes, 50 mis en quarantaine et journalisés." % MONO,
        "• Certains fichiers réparés contiennent <b>2 articles</b> : l'ETL ne suppose jamais « 1 fichier = 1 article ».",
        "• <b>31 PMID en double</b>, au contenu identique → dédoublonnage sur le PMID avant chargement.",
        "• Variantes de casse (<i>eng / ENG</i>, <i>Journal Article / JOURNAL ARTICLE</i>) → normalisation avant la "
        "recherche de clés.",
    ], "warn"))

    f.append(PageBreak())
    f.append(P("3.2 Requêter les tables de liaison sans double comptage", "h2"))
    f.append(P("Dès qu'une requête traverse une table de liaison, chaque article apparaît <b>une fois par valeur liée</b>. "
               "Sur les fichiers valides, joindre les articles à leurs MeSH produit <b>35 778 lignes</b> pour "
               "<b>2 608 articles</b> indexés : un <font name='%s'>COUNT(*)</font> serait faux d'un facteur ≈ 14." % MONO))
    f.append(code("""
-- FAUX : un article ayant 10 MeSH est compté 10 fois
SELECT d.year, COUNT(*) AS nb_articles
FROM   mart.fact_article a
JOIN   mart.bridge_article_mesh b ON b.article_key = a.article_key
JOIN   mart.dim_date d            ON d.date_key    = a.pub_date_key
GROUP  BY d.year;

-- JUSTE : chaque article n'est compté qu'une fois
SELECT d.year, COUNT(DISTINCT a.article_key) AS nb_articles
FROM   ...  (mêmes jointures)
GROUP  BY d.year;
"""))
    f.append(sp(4))
    f.append(table([
        ["Situation", "Bonne pratique"],
        ["Compter des articles en passant par un bridge", "<font name='%s'>COUNT(DISTINCT a.article_key)</font>" % MONO],
        ["Sommer une mesure d'article (nb_authors…) avec un filtre sur un MeSH",
         "Filtrer avec <font name='%s'>EXISTS</font> / <font name='%s'>IN</font> au lieu d'une jointure, pour garder 1 ligne par article" % (MONO, MONO)],
        ["Moyenne par article (auteurs par article…)", "Calculer sur <font name='%s'>fact_article</font> seule, jamais après une jointure de bridge" % MONO],
        ["Compter par MeSH (articles par thème)", "Jointure normale : ici, le grain voulu est bien « article × MeSH »"],
        ["Tableau de bord BI", "Mesures définies une fois dans la couche sémantique (<font name='%s'>DISTINCTCOUNT</font>), testées sur des totaux connus" % MONO],
    ], [7 * cm, 10 * cm]))
    f.append(sp(4))
    f.append(code("""
-- Somme correcte d'une mesure d'article filtrée sur un thème MeSH
SELECT SUM(a.nb_authors)
FROM   mart.fact_article a
WHERE  EXISTS (SELECT 1
               FROM   mart.bridge_article_mesh b
               JOIN   mart.dim_mesh m ON m.mesh_key = b.mesh_key
               WHERE  b.article_key = a.article_key
               AND    m.descriptor_name = 'Prostatic Neoplasms');
"""))
    f.append(PageBreak())

    # ---------------- section 4
    f.append(P("4. Fiche mémo « Questions / Réponses jury »", "h1"))
    f.append(P("Réponses courtes, à compléter oralement par un exemple tiré des données."))
    qa = [
        ["#", "Question piège du jury", "Réponse courte et percutante"],
        ["1", "Pourquoi ne pas avoir fait un simple schéma en étoile ?",
         "Parce que PubMed contient <b>deux grains</b> : l'article et la signature d'auteur. Une seule table "
         "aurait répété les mesures d'article pour chaque auteur (×7 en moyenne). Deux faits partageant des "
         "dimensions conformes = deux étoiles cohérentes, donc une constellation."],
        ["2", "Pourquoi une vue plutôt que deux tables de dates ?",
         "Une seule source de vérité : un seul chargement, aucune copie qui diverge, zéro stockage en plus. "
         "La vue donne à chaque rôle un nom métier clair (« année de publication » vs « année de création ») "
         "et supprime la boucle dans l'outil de BI."],
        ["3", "Comment éviter de compter deux fois un article qui a 10 termes MeSH ?",
         "Les MeSH sont dans une <b>table de liaison</b>, pas dans le fait : le fait reste à 1 ligne par article. "
         "Quand on traverse la liaison, on compte avec <font name='%s'>COUNT(DISTINCT article_key)</font> ou on filtre "
         "avec <font name='%s'>EXISTS</font>. Sans ça : 35 778 au lieu de 2 608." % (MONO, MONO)],
        ["4", "Pourquoi ne pas relier directement les deux tables de faits ?",
         "Grains différents → effet d'éventail, puis produit cartésien avec les bridges (6 auteurs × 10 MeSH = "
         "60 lignes). On fait du <b>drill-across</b> : chaque fait est agrégé séparément sur une dimension "
         "conforme, puis on assemble. Le <font name='%s'>pmid</font> reste une dimension dégénérée." % MONO],
        ["5", "Le flocon ne contredit-il pas Kimball et ne ralentit-il pas les requêtes ?",
         "Kimball admet les dimensions annexes (<i>outriggers</i>) pour un référentiel partagé. Ici, le flocon "
         "est limité au pays (≈ 250 lignes) : jointure négligeable, mais un seul point de correction pour "
         "659 variantes brutes et une hiérarchie naturelle Affiliation → Pays respectée."],
    ]
    f.append(table(qa, [0.7 * cm, 5.2 * cm, 11.1 * cm]))
    f.append(sp(10))
    f.append(P("Questions bonus (souvent posées)", "h2"))
    f.append(table([
        ["Question", "Réponse courte"],
        ["Que faites-vous des fichiers XML corrompus ?",
         "Diagnostic automatique : 103 réparés par 5 règles déterministes et vérifiées, 50 en quarantaine. Chaque "
         "fichier est tracé dans <font name='%s'>meta.etl_file_log</font> : 4 036 = 3 883 + 103 + 50." % MONO],
        ["Pourquoi une clé -1 dans chaque dimension ?",
         "Pour qu'aucune clé étrangère ne soit NULL : les jointures internes ne perdent aucune ligne et "
         "« Inconnu » apparaît explicitement dans les rapports (ex. 46 % de signatures sans affiliation)."],
        ["Comment gérez-vous les homonymes d'auteurs ?",
         "Limite assumée en V1 : clé = nom + prénom complets normalisés (ORCID présent à 0,2 % seulement). "
         "V2 : désambiguïsation par co-auteurs et affiliations. Les classements par pays restent fiables."],
    ], [5.5 * cm, 11.5 * cm]))
    f.append(sp(10))
    f.append(box("Conseil pour l'oral", [
        "Pour chaque question, suivez la structure <b>Contrainte des données → Choix → Bénéfice mesurable</b>. "
        "Un chiffre tiré du profilage (35 778 vs 2 608, 659 variantes de pays, 46 % sans affiliation) "
        "convainc plus qu'une définition de cours."], "info"))

    doc.build(f, onFirstPage=on_page, onLaterPages=on_page)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("Justification_Architecture_DWH_PubMed.pdf")
    build(out)
    print(f"PDF created: {out.resolve()} ({out.stat().st_size / 1024:.0f} KB) — {date.today():%d/%m/%Y}")
