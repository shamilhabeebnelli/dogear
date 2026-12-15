import pathlib

import pytest

from dogear.fetch import Page

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def page_from(name: str, url: str = "https://example.com/x") -> Page:
    html = (FIXTURES / f"{name}.html").read_text()
    return Page(url=url, final_url=url, status=200, content_type="text/html", html=html)


@pytest.fixture
def article_page():
    return page_from("article")
