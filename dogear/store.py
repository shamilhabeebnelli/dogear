"""SQLite storage with an FTS5 index over the saved titles and text."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .extract import Article
from .fetch import canonical

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL DEFAULT '',
    byline TEXT NOT NULL DEFAULT '',
    site_name TEXT NOT NULL DEFAULT '',
    published TEXT NOT NULL DEFAULT '',
    added_at INTEGER NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    link_density REAL NOT NULL DEFAULT 0,
    confidence TEXT NOT NULL DEFAULT 'medium',
    method TEXT NOT NULL DEFAULT '',
    warnings TEXT NOT NULL DEFAULT '[]',
    text TEXT NOT NULL,
    content_hash TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    title, text, content='items', content_rowid='id', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
    INSERT INTO items_fts(rowid, title, text) VALUES (new.id, new.title, new.text);
END;
CREATE TRIGGER IF NOT EXISTS items_ad AFTER DELETE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, text) VALUES ('delete', old.id, old.title, old.text);
END;
CREATE TRIGGER IF NOT EXISTS items_au AFTER UPDATE ON items BEGIN
    INSERT INTO items_fts(items_fts, rowid, title, text) VALUES ('delete', old.id, old.title, old.text);
    INSERT INTO items_fts(rowid, title, text) VALUES (new.id, new.title, new.text);
END;
"""

FIELDS = ("id", "url", "canonical_url", "title", "byline", "site_name", "published", "added_at",
          "word_count", "link_density", "confidence", "method", "warnings", "text", "content_hash")


@dataclass
class Item:
    id: int
    url: str
    canonical_url: str
    title: str
    byline: str
    site_name: str
    published: str
    added_at: int
    word_count: int
    link_density: float
    confidence: str
    method: str
    warnings: List[str]
    text: str
    content_hash: str

    @property
    def excerpt(self) -> str:
        flat = re.sub(r"\s+", " ", self.text).strip()
        return flat[:280].rsplit(" ", 1)[0] + ("…" if len(flat) > 280 else "")

    @property
    def added_on(self) -> str:
        return time.strftime("%d %b %Y", time.localtime(self.added_at))


def _row_to_item(row: sqlite3.Row) -> Item:
    data = {key: row[key] for key in FIELDS}
    data["warnings"] = json.loads(data.get("warnings") or "[]")
    return Item(**data)


OPERATORS = {"and", "or", "not", "near"}


def match_query(query: str) -> str:
    terms = [term for term in re.findall(r"[A-Za-z0-9']+", query or "")
             if term.lower() not in OPERATORS]
    return " AND ".join(f'"{term}"' for term in terms)


class Store:
    def __init__(self, path: str = "dogear.db"):
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def save(self, article: Article) -> Tuple[Item, bool]:
        url = article.canonical_url
        existing = self.conn.execute("SELECT * FROM items WHERE canonical_url = ?", (url,)).fetchone()
        if existing is not None:
            return _row_to_item(existing), False
        digest = hashlib.sha256(article.text.encode("utf-8")).hexdigest()
        cursor = self.conn.execute(
            "INSERT INTO items (url, canonical_url, title, byline, site_name, published, added_at,"
            " word_count, link_density, confidence, method, warnings, text, content_hash)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (article.url, url, article.title, article.byline, article.site_name, article.published,
             int(time.time()), article.word_count, article.link_density, article.confidence,
             article.method, json.dumps(article.warnings), article.text, digest),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return _row_to_item(row), True

    def get(self, item_id: int) -> Optional[Item]:
        row = self.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return _row_to_item(row) if row else None

    def find_by_url(self, url: str) -> Optional[Item]:
        row = self.conn.execute("SELECT * FROM items WHERE canonical_url = ?",
                                (canonical(url),)).fetchone()
        return _row_to_item(row) if row else None

    def recent(self, limit: int = 50) -> List[Item]:
        rows = self.conn.execute("SELECT * FROM items ORDER BY added_at DESC, id DESC LIMIT ?",
                                 (limit,)).fetchall()
        return [_row_to_item(row) for row in rows]

    def search(self, query: str, limit: int = 25) -> List[Tuple[Item, str, float]]:
        match = match_query(query)
        if not match:
            return []
        rows = self.conn.execute(
            "SELECT items.*, snippet(items_fts, 1, '[[', ']]', '…', 18) AS snip,"
            " bm25(items_fts) AS score FROM items_fts"
            " JOIN items ON items.id = items_fts.rowid"
            " WHERE items_fts MATCH ? ORDER BY score LIMIT ?", (match, limit)).fetchall()
        return [(_row_to_item(row), row["snip"] or "", float(row["score"])) for row in rows]

    def delete(self, item_id: int) -> bool:
        cursor = self.conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def stats(self) -> dict:
        row = self.conn.execute("SELECT count(*) AS n, coalesce(sum(word_count), 0) AS words,"
                                " coalesce(sum(length(text)), 0) AS chars FROM items").fetchone()
        return {"items": row["n"], "words": row["words"], "chars": row["chars"]}
