import pytest

from conftest import FIXTURES
from dogear.app import create_app
from dogear.fetch import FetchError, Page


def fake_fetcher(url: str) -> Page:
    if "broken" in url:
        raise FetchError("the server answered 404")
    html = (FIXTURES / "article.html").read_text()
    return Page(url=url, final_url=url, status=200, content_type="text/html", html=html)


@pytest.fixture
def client():
    app = create_app(":memory:", fetcher=fake_fetcher)
    app.config.update(TESTING=True)
    return app.test_client()


def test_health_reports_the_store(client):
    assert client.get("/healthz").get_json()["ok"] is True


def test_api_save_then_search(client):
    saved = client.post("/api/save", json={"url": "https://example.com/notebook"})
    assert saved.status_code == 201
    body = saved.get_json()
    assert body["title"] == "The quiet return of the paper notebook"
    assert body["created"] is True

    again = client.post("/api/save", json={"url": "https://example.com/notebook"})
    assert again.status_code == 200 and again.get_json()["created"] is False

    found = client.get("/api/search?q=notebook").get_json()
    assert found["results"][0]["title"] == "The quiet return of the paper notebook"
    assert "<mark>" in found["results"][0]["snippet"]


def test_api_save_needs_a_url(client):
    assert client.post("/api/save", json={}).status_code == 400


def test_api_save_reports_a_failed_fetch(client):
    response = client.post("/api/save", json={"url": "https://example.com/broken"})
    assert response.status_code == 502
    assert "404" in response.get_json()["error"]


def test_reader_page_shows_the_text(client):
    client.post("/api/save", json={"url": "https://example.com/notebook"})
    page = client.get("/item/1")
    assert page.status_code == 200
    assert b"paper notebook" in page.data
    assert b"notify you" in page.data


def test_delete_endpoint(client):
    client.post("/api/save", json={"url": "https://example.com/notebook"})
    assert client.delete("/api/items/1").status_code == 200
    assert client.get("/api/items").get_json() == []
    assert client.delete("/api/items/1").status_code == 404
