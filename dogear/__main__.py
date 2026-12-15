"""Command line: serve the app, or save and search from a terminal."""
from __future__ import annotations

import argparse
import sys

from .app import create_app
from .extract import extract
from .fetch import FetchError, fetch
from .store import Store


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="dogear", description="save a page, keep the reading")
    parser.add_argument("--db", default="dogear.db", help="sqlite file to keep items in")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    add = sub.add_parser("add", help="save one link")
    add.add_argument("url")

    sub.add_parser("list", help="show what is saved")

    find = sub.add_parser("search", help="search saved text")
    find.add_argument("query")

    args = parser.parse_args(argv)
    command = args.command or "serve"

    if command == "serve":
        app = create_app(args.db)
        app.run(host=getattr(args, "host", "127.0.0.1"), port=getattr(args, "port", 8000))
        return 0

    store = Store(args.db)
    try:
        if command == "add":
            article = extract(fetch(args.url))
            item, created = store.save(article)
            print(f"{'saved' if created else 'already saved'} #{item.id}: {item.title}")
            print(f"{item.word_count} words, {item.confidence} confidence, method {item.method}")
            for warning in article.warnings:
                print(f"  note: {warning}")
            return 0 if created else 0
        if command == "list":
            for item in store.recent(50):
                print(f"#{item.id:<4} {item.confidence:<6} {item.word_count:>6}w  {item.title[:70]}")
            return 0
        if command == "search":
            for item, snippet, score in store.search(args.query):
                print(f"#{item.id:<4} {item.title[:70]}")
                print(f"      {snippet.replace('[[', '').replace(']]', '')}")
            return 0
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
