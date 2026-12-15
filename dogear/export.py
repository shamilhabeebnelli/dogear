"""Write the library out as a static site, for free static hosting."""
from __future__ import annotations

import hashlib
import html
import json
import pathlib
from typing import Iterable, Optional

from .store import Item, Store

PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="style.css?v={stamp}">
</head><body>
<header class="bar"><a class="mark" href="index.html">dogear</a>
<form class="find" onsubmit="return runSearch(event)">
<input id="q" type="search" placeholder="search everything saved" aria-label="search">
<button type="submit">find</button></form></header>
<p class="standin">Search here runs in the browser as a stand-in for the service, which ranks with
SQLite FTS5 bm25 over the same text. The extractor, the storage and the confidence notes are the
real thing; the ranking numbers you see in the demo are the stand-in's.</p>
<main>{body}</main>
<footer class="foot">dogear, a read-later service. This demo was built by the service itself from the
ten links in <a href="https://github.com/shamilhabeebnelli/dogear/blob/main/scripts/seeds.txt">seeds.txt</a>.
Free software under the GPL-3.0.</footer>
<script>window.DOGEAR_STAMP = "{stamp}";</script>
<script src="app.js?v={stamp}"></script>
</body></html>
"""


def _row(item: Item) -> str:
    warning = "".join(f"<li>{html.escape(text)}</li>" for text in item.warnings)
    block = f'<ul class="warn">{warning}</ul>' if warning else ""
    return (f'<li class="row"><a class="title" href="item-{item.id}.html">{html.escape(item.title)}</a>'
            f'<p class="snip">{html.escape(item.excerpt)}</p>'
            f'<p class="meta">{html.escape(item.site_name)} · {item.word_count} words · '
            f'<span class="conf conf-{item.confidence}">{item.confidence} confidence</span></p>{block}</li>')


def _reader(item: Item) -> str:
    paragraphs = "\n".join(f"<p>{html.escape(block)}</p>" for block in item.text.split("\n\n") if block.strip())
    warning = "".join(f"<li>{html.escape(text)}</li>" for text in item.warnings)
    warn = f'<ul class="warn">{warning}</ul>' if warning else ""
    meta = f'{html.escape(item.site_name)} · {item.word_count} words · {item.confidence} confidence'
    return (f'<article class="read"><p class="meta">{meta}</p><h1>{html.escape(item.title)}</h1>{warn}'
            f'<div class="text">{paragraphs}</div>'
            f'<p class="source"><a href="{html.escape(item.url)}" rel="noreferrer">original</a> · '
            f'extracted with {html.escape(item.method)}</p></article>')


def _payload(items: Iterable[Item]) -> list:
    return [{"id": item.id, "title": item.title, "site": item.site_name, "href": f"item-{item.id}.html",
             "excerpt": item.excerpt, "words": item.word_count, "confidence": item.confidence,
             "warnings": item.warnings, "text": item.text} for item in items]


def export_site(store: Store, out_dir: str, page_title: str = "dogear: saved reading",
                assets: Optional[str] = None) -> dict:
    target = pathlib.Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    source = pathlib.Path(assets) if assets else pathlib.Path(__file__).parent / "static"
    digest = hashlib.sha1()
    for name in ("style.css", "app.js"):
        asset = source / name
        if asset.exists():
            digest.update(asset.read_bytes())
    digest.update(str(store.stats()["items"]).encode())
    stamp = digest.hexdigest()[:8]
    items = store.recent(200)
    for item in items:
        (target / f"item-{item.id}.html").write_text(
            PAGE.format(title=html.escape(item.title), body=_reader(item), stamp=stamp), encoding="utf-8")
    listing = "".join(_row(item) for item in items) or '<p class="empty">Nothing saved yet.</p>'
    (target / "index.html").write_text(PAGE.format(
        title=html.escape(page_title), stamp=stamp,
        body=('<h2 class="head" id="recent-head">recently kept</h2>'
              f'<ul class="list" id="recent">{listing}</ul><div id="results"></div>')), encoding="utf-8")
    (target / "data.json").write_text(json.dumps(_payload(items), ensure_ascii=False), encoding="utf-8")

    for name in ("style.css", "app.js"):
        origin = source / name
        if origin.exists():
            (target / name).write_text(origin.read_text(encoding="utf-8"), encoding="utf-8")
    return {"items": len(items), "out": str(target)}
