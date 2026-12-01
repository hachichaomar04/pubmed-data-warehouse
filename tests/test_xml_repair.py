"""Unit tests of the XML repair rules (one test per defect found during profiling)."""

from pathlib import Path

import pytest

from pubmed_dwh.xml_repair import parse_file

ARTICLE = """<PubmedArticle>
    <MedlineCitation Owner="NLM" Status="MEDLINE">
        <PMID Version="1">{pmid}</PMID>
        <DateCreated><Year>2015</Year><Month>11</Month><Day>28</Day></DateCreated>
        <Article PubModel="Print">
            <Journal><Title>Test journal</Title></Journal>
            <ArticleTitle>{title}</ArticleTitle>
        </Article>
        <MedlineJournalInfo><NlmUniqueID>123</NlmUniqueID></MedlineJournalInfo>
    </MedlineCitation>
</PubmedArticle>"""

BOM = b"\xef\xbb\xbf"


def write(tmp_path: Path, content: str | bytes, name: str = "t.xml") -> Path:
    p = tmp_path / name
    p.write_bytes(content if isinstance(content, bytes) else BOM + content.encode("utf-8"))
    return p


def art(pmid: str = "1", title: str = "Title") -> str:
    return ARTICLE.format(pmid=pmid, title=title)


def test_valid_file_with_bom(tmp_path):
    r = parse_file(write(tmp_path, f"<PubmedArticleSet>\n{art()}\n</PubmedArticleSet>"))
    assert r.status == "valid" and len(r.articles) == 1 and r.rules == []


def test_missing_lt_on_root(tmp_path):
    r = parse_file(write(tmp_path, f"PubmedArticleSet>\n{art()}\n</PubmedArticleSet>"))
    assert r.status == "repaired" and "missing_lt_root" in r.rules


def test_misplaced_root_close_and_two_articles(tmp_path):
    body = art("1").replace("<PubmedArticle>", "</PubmedArticleSet>", 1)
    second = art("2").replace("<PubmedArticle>", "</PubmedArticleSet>", 1)
    content = f"<PubmedArticleSet>\n{body}\n\n{second}\n\n<PubmedArticle>"
    r = parse_file(write(tmp_path, content))
    assert r.status == "repaired"
    assert {"misplaced_root_close", "broken_tail"} <= set(r.rules)
    assert [a.findtext("MedlineCitation/PMID") for a in r.articles] == ["1", "2"]


def test_cp1252_encoding(tmp_path):
    content = f"<PubmedArticleSet>\n{art(title='© Society')}\n</PubmedArticleSet>".encode("cp1252")
    r = parse_file(write(tmp_path, BOM + content))
    assert r.status == "repaired" and "encoding_cp1252" in r.rules
    assert r.articles[0].findtext("MedlineCitation/Article/ArticleTitle") == "© Society"


def test_unescaped_lt(tmp_path):
    r = parse_file(write(tmp_path, f"<PubmedArticleSet>\n{art(title='PSA <0.5 ng/ml')}\n</PubmedArticleSet>"))
    assert r.status == "repaired" and "unescaped_lt" in r.rules
    assert "<0.5" in r.articles[0].findtext("MedlineCitation/Article/ArticleTitle")


def test_truncated_file_is_quarantined(tmp_path):
    content = f"<PubmedArticleSet>\n{art()}"[:-60]
    r = parse_file(write(tmp_path, content))
    assert r.status == "quarantined" and r.articles == [] and "truncated" in r.error


@pytest.mark.parametrize("missing", ["<ArticleTitle>Title</ArticleTitle>"])
def test_missing_fragment_is_quarantined(tmp_path, missing):
    content = f"<PubmedArticleSet>\n{art().replace(missing, '')}\n</PubmedArticleSet>"
    r = parse_file(write(tmp_path, content))
    assert r.status == "quarantined" and r.articles == []
