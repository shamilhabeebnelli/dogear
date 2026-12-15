"""The web side: save a link, read it back, search what was saved."""
from __future__ import annotations

import os
from typing import Callable, Optional

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

from .extract import extract
from .fetch import FetchError, fetch
from .store import Store


def _item_payload(item) -> dict:
    return {"id": item.id, "url": item.url, "title": item.title, "byline": item.byline,
            "site_name": item.site_name, "published": item.published, "added_at": item.added_at,
            "word_count": item.word_count, "confidence": item.confidence, "method": item.method,
            "warnings": item.warnings, "excerpt": item.excerpt}


def create_app(db_path: Optional[str] = None, fetcher: Callable = fetch) -> Flask:
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("DOGEAR_DB", "dogear.db")
    store = Store(app.config["DB_PATH"])
    app.config["STORE"] = store

    def save_url(url: str) -> tuple:
        page = fetcher(url)
        article = extract(page)
        item, created = store.save(article)
        return item, created, article

    @app.get("/")
    def index():
        query = (request.args.get("q") or "").strip()
        results = store.search(query) if query else []
        return render_template("index.html", items=store.recent(60), results=results,
                               query=query, stats=store.stats(), error=request.args.get("error"))

    @app.post("/save")
    def save_form():
        url = (request.form.get("url") or "").strip()
        if not url:
            return redirect(url_for("index", error="Paste a link first."))
        try:
            item, created, _ = save_url(url)
        except FetchError as exc:
            return redirect(url_for("index", error=str(exc)))
        return redirect(url_for("read", item_id=item.id))

    @app.get("/item/<int:item_id>")
    def read(item_id: int):
        item = store.get(item_id)
        if item is None:
            abort(404)
        return render_template("item.html", item=item)

    @app.post("/item/<int:item_id>/delete")
    def remove(item_id: int):
        store.delete(item_id)
        return redirect(url_for("index"))

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True, **store.stats()})

    @app.get("/api/items")
    def api_items():
        return jsonify([_item_payload(item) for item in store.recent(100)])

    @app.get("/api/items/<int:item_id>")
    def api_item(item_id: int):
        item = store.get(item_id)
        if item is None:
            return jsonify({"error": "not found"}), 404
        payload = _item_payload(item)
        payload["text"] = item.text
        return jsonify(payload)

    @app.get("/api/search")
    def api_search():
        query = (request.args.get("q") or "").strip()
        if not query:
            return jsonify({"query": "", "results": []})
        hits = store.search(query, limit=int(request.args.get("limit", 25)))
        return jsonify({"query": query, "results": [
            {**_item_payload(item), "snippet": snippet.replace("[[", "<mark>").replace("]]", "</mark>"),
             "score": round(score, 4)} for item, snippet, score in hits]})

    @app.post("/api/save")
    def api_save():
        body = request.get_json(silent=True) or {}
        url = (body.get("url") or "").strip()
        if not url:
            return jsonify({"error": "send {\"url\": \"...\"}"}), 400
        try:
            item, created, article = save_url(url)
        except FetchError as exc:
            return jsonify({"error": str(exc)}), 502
        return jsonify({**_item_payload(item), "created": created,
                        "warnings": article.warnings}), (201 if created else 200)

    @app.delete("/api/items/<int:item_id>")
    def api_delete(item_id: int):
        if not store.delete(item_id):
            return jsonify({"error": "not found"}), 404
        return jsonify({"deleted": item_id})

    return app
