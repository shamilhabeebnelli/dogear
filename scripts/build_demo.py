"""Save a fixed list of links with dogear and write the static demo site."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from dogear.export import export_site
from dogear.extract import extract
from dogear.fetch import FetchError, fetch
from dogear.store import Store


def main() -> int:
    seeds = pathlib.Path(__file__).parent / "seeds.txt"
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "_site")
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    store = Store(path)
    saved = failed = 0
    for url in [line.strip() for line in seeds.read_text().splitlines() if line.strip()]:
        try:
            article = extract(fetch(url))
        except FetchError as exc:
            print(f"skip {url}: {exc}")
            failed += 1
            continue
        if article.word_count < 80:
            print(f"skip {url}: only {article.word_count} words")
            failed += 1
            continue
        item, created = store.save(article)
        saved += 1
        print(f"{'saved' if created else 'had'} #{item.id} {item.word_count}w {item.confidence} {item.title[:60]}")
    summary = export_site(store, str(out), "dogear: a read-later service")
    store.close()
    os.unlink(path)
    print(f"wrote {summary['items']} items to {summary['out']} ({saved} saved, {failed} skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
