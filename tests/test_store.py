import pytest

from dogear.extract import Article
from dogear.store import Store, match_query


def make(text: str, title: str = "Rook endgames", url: str = "https://example.com/rook") -> Article:
    return Article(url=url, final_url=url, title=title, byline="", site_name="example.com",
                   published="", text=text, word_count=len(text.split()), link_density=0.1,
                   confidence="high", method="trafilatura", warnings=[])


@pytest.fixture
def store():
    handle = Store(":memory:")
    yield handle
    handle.close()


def test_save_then_read_back(store):
    item, created = store.save(make("Rook endgames are won by cutting the king off along the file. " * 20))
    assert created is True
    again = store.get(item.id)
    assert again.title == "Rook endgames"
    assert again.word_count == item.word_count
    assert again.warnings == []


def test_same_url_is_not_saved_twice(store):
    first, created = store.save(make("one two three " * 40))
    second, created_again = store.save(make("completely different text " * 40))
    assert created is True and created_again is False
    assert first.id == second.id
    assert store.stats()["items"] == 1


def test_search_ranks_the_mentioning_document_first(store):
    store.save(make("A long piece about bread and ovens and flour and water. " * 20,
                    title="Bread", url="https://example.com/bread"))
    store.save(make("A note on rook endgames and the Lucena position. " * 5,
                    title="Endgames", url="https://example.com/endgames"))
    hits = store.search("lucena")
    assert len(hits) == 1
    item, snippet, score = hits[0]
    assert item.title == "Endgames"
    assert "[[Lucena]]" in snippet


def test_search_ignores_fts_syntax(store):
    store.save(make("Rook endgames are won by cutting the king off along the file. " * 10))
    assert store.search("rook (") != []
    assert store.search("rook OR endgame") != []
    assert store.search('"unclosed') == []


def test_delete_removes_it_from_search(store):
    item, _ = store.save(make("Rook endgames are won by cutting the king off along the file. " * 10))
    assert store.delete(item.id) is True
    assert store.search("rook") == []
    assert store.stats()["items"] == 0


def test_match_query_quotes_terms():
    assert match_query("rook endgame") == '"rook" AND "endgame"'
    assert match_query("rook AND endgame") == '"rook" AND "endgame"'
    assert match_query("  ") == ""
