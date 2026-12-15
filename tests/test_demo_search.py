import json
import pathlib
import shutil
import subprocess

import pytest

from dogear.export import export_site
from dogear.store import Store

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "dogear" / "static" / "app.js"


def add(store, title, text, url):
    from dogear.extract import Article

    store.save(Article(url=url, final_url=url, title=title, byline="", site_name="example.com",
                       published="", text=text, word_count=len(text.split()), link_density=0.1,
                       confidence="high", method="trafilatura", warnings=[]))


@pytest.fixture
def demo(tmp_path):
    store = Store(str(tmp_path / "demo.db"))
    add(store, "Rook (chess)", "The rook is a piece. In the endgame rooks come into their own. " * 20,
        "https://example.com/rook")
    add(store, "Commonplace book", "Notebooks used to compile notes, proverbs and recipes. " * 20,
        "https://example.com/commonplace")
    out = tmp_path / "site"
    export_site(store, str(out))
    store.close()
    return out


def test_demo_search_puts_the_matching_article_first(demo):
    if shutil.which("node") is None:
        pytest.skip("node is not installed here")
    rows = json.loads((demo / "data.json").read_text())
    script = (
        "const app = require(%r);"
        "const rows = JSON.parse(require('fs').readFileSync(%r, 'utf8'));"
        "app.indexRows(rows);"
        "const hits = app.search(app.tokens('endgame'));"
        "console.log(JSON.stringify(hits.map(h => h.entry.row.title)));"
    ) % (str(SCRIPT), str(demo / "data.json"))
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    titles = json.loads(out.stdout)
    assert titles[0] == "Rook (chess)"
    assert titles.count("Rook (chess)") == 1


def test_demo_page_says_search_is_a_stand_in(demo):
    index = (demo / "index.html").read_text()
    assert "stand-in" in index
    assert "data.json" not in index


def test_snippet_skips_diagram_rows(demo):
    if shutil.which("node") is None:
        pytest.skip("node is not installed here")
    text = "| 2 | | 1 | | | | | | | | |\nThe rook rules the open file in the endgame, which is where it matters.\n"
    script = ("const app = require(%r);"
              "console.log(app.snippet(%s, ['endgame']));") % (str(SCRIPT), json.dumps(text))
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert "|" not in out.stdout
    assert "open file" in out.stdout
