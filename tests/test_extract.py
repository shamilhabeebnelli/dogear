from conftest import page_from
from dogear.extract import extract, prose_share, word_count
from dogear.fetch import Page, canonical, site_of


def test_clean_article_is_high_confidence(article_page):
    article = extract(article_page)
    assert article.confidence == "high"
    assert article.warnings == []
    assert article.title == "The quiet return of the paper notebook"
    assert article.site_name == "Field Notes"
    assert article.byline == "Maya Chandran"
    assert article.published.startswith("2026-11-04")
    assert article.word_count > 250
    assert "notify you" in article.text
    assert "Related" not in article.text
    assert "Privacy policy" not in article.text


def test_navigation_page_is_flagged():
    article = extract(page_from("nav_heavy"))
    assert "link heavy" in " ".join(article.warnings)
    assert article.confidence != "high"


def test_cookie_wall_is_named():
    article = extract(page_from("cookie_wall"))
    assert any("cookie" in warning for warning in article.warnings)
    assert article.confidence == "low"


def test_paywall_is_named():
    article = extract(page_from("paywall"))
    assert any("paywall" in warning for warning in article.warnings)
    assert article.confidence == "low"


def test_cut_off_text_is_named():
    article = extract(page_from("truncated"))
    assert any("mid sentence" in warning for warning in article.warnings)
    assert article.confidence == "low"


def test_excerpt_stops_on_a_word(article_page):
    excerpt = extract(article_page).excerpt
    assert excerpt.endswith("…")
    assert not excerpt[:-1].endswith(" ")


def test_prose_share_separates_articles_from_lists():
    article = "The pier came back one plank at a time, and the town learned to keep a rota.\n" * 4
    listing = "Council approves new bus lanes\nStorm warning issued for the coast\nRail strike called off\n"
    assert prose_share(article) > 0.9
    assert prose_share(listing) < 0.1


def test_word_count_keeps_hyphenated_words_together():
    assert word_count("one, two; three-four's five.") == 4
    assert word_count("") == 0


def test_plain_text_page_is_kept():
    page = Page(url="https://example.com/a.txt", final_url="https://example.com/a.txt", status=200,
                content_type="text/plain", html="a line of plain text\n\n" * 40)
    article = extract(page)
    assert article.word_count > 60
    assert article.method == "plain-text"


def test_canonical_drops_noise():
    assert canonical("https://www.Example.com/a/b/?x=1#frag") == "https://example.com/a/b?x=1"
    assert site_of("https://www.example.com/a") == "example.com"


def test_diagram_rows_and_edit_markers_are_dropped():
    from dogear.extract import _clean

    raw = "The rook moves in straight lines.\n| | a | b | c | d | e | f | g | h | |\n| 8 | | | | | | | | | 8 |\n[edit]\nIt cannot jump over pieces."
    cleaned = _clean(raw)
    assert "a | b | c" not in cleaned
    assert "[edit]" not in cleaned
    assert "straight lines" in cleaned and "cannot jump" in cleaned
