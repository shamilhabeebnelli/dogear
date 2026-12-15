import json
import pathlib

from dogear.export import export_site
from dogear.store import Store


def make_store(tmp_path: pathlib.Path) -> Store:
    store = Store(str(tmp_path / "t.db"))
    store.save(__import__("dogear.extract", fromlist=["Article"]).Article(
        url="https://example.com/a", final_url="https://example.com/a", title="Paper & ink",
        byline="", site_name="example.com", published="", text="A paragraph about paper. " * 20,
        word_count=100, link_density=0.1, confidence="high", method="trafilatura", warnings=["a note"]))
    return store


def test_export_writes_a_readable_site(tmp_path):
    store = make_store(tmp_path)
    out = tmp_path / "site"
    summary = export_site(store, str(out))
    assert summary["items"] == 1
    index = (out / "index.html").read_text()
    assert "Paper &amp; ink" in index
    assert "item-1.html" in index
    reader = (out / "item-1.html").read_text()
    assert "A paragraph about paper." in reader and "a note" in reader
    data = json.loads((out / "data.json").read_text())
    assert data[0]["title"] == "Paper & ink"
    assert (out / "app.js").exists() and (out / "style.css").exists()
    store.close()
