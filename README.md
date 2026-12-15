# dogear

Save a page, keep the reading, find it again by what it said.

dogear is a read-later service that does its own extraction and its own search. You give it a link, it fetches the page, pulls the article out of it, tells you how much to trust what it got, and stores the text in SQLite with an FTS5 index over it. There is a small reader on top.

It is not a wrapper around a reading service and it has no external database: one Python process and one SQLite file.

## Why the extractor reports on itself

Every saved item carries a confidence and, when something is off, a note saying what:

- `paywall or teaser: only the public opening was available`
- `cookie or consent wall in the way: the visible text is mostly the notice`
- `link heavy: this reads like a list or navigation page, not an article`
- `list or index page: most lines are headlines rather than sentences`
- `text stops mid sentence: the article is probably incomplete`

A read-later tool that silently saves the cookie notice instead of the article is worse than one that refuses. The signals behind those notes are measured, not guessed: link density of the chosen block, prose share of the extracted lines (words in sentence-like lines over total words), paywall and consent wording on the page, and whether the last line ends mid-sentence.

## How it works

1. `dogear/fetch.py` fetches with a size cap, a timeout, gzip, and a redirect-aware canonical URL.
2. `dogear/extract.py` runs trafilatura first, falls back to the densest text block in the DOM, then to trafilatura's recall mode, and scores the result.
3. `dogear/store.py` keeps items in SQLite and mirrors title and text into an FTS5 table with `porter unicode61` tokenising, ranked with `bm25()` and returned with `snippet()` highlights.
4. `dogear/app.py` is the web side: a reader, a save box, search, and a small JSON API.

## Run it

```
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m dogear --db dogear.db serve --port 8000
```

Or from the command line without the browser:

```
python -m dogear add https://en.wikipedia.org/wiki/Rook_\(chess\)
python -m dogear search "lucena"
python -m dogear list
```

## API

| Method | Path | What it does |
| --- | --- | --- |
| `POST` | `/api/save` | `{"url": "..."}` fetches, extracts, stores. `201` when new, `200` when already saved, `502` when the fetch fails |
| `GET` | `/api/items` | recent items, newest first |
| `GET` | `/api/items/<id>` | one item including its text |
| `GET` | `/api/search?q=` | ranked hits with `<mark>` snippets |
| `DELETE` | `/api/items/<id>` | remove one item |
| `GET` | `/healthz` | liveness plus item and word counts |

## What the extractor actually does, measured

Checked against live pages on 15 December 2026:

| Page | Result |
| --- | --- |
| Wikipedia article | 2,790 words, high confidence, nav and references left out |
| Python docs page | 10,830 words, high confidence, sidebar left out |
| BBC News front page | flagged link heavy, medium confidence |
| The Guardian front page | flagged as a list of headlines, medium confidence |
| Hacker News, Lobsters | flagged link heavy and headline-only |
| nytimes.com | fetch refused with 403, reported as a failed fetch |

### Where it does badly

Measured on 15 December 2026, same run, same code:

| Page | What dogear did | Verdict |
| --- | --- | --- |
| nytimes.com | fetch refused, 403 | fails, and says so |
| washingtonpost.com | no answer inside 15s | fails, and says so |
| medium.com | fetch refused, 403 | fails, and says so |
| reddit.com/r/programming | fetch refused, 403 | fails, and says so |
| arxiv.org PDF | 0 words, `nothing readable was found`, low confidence | out of scope, refuses |
| developer.apple.com Swift docs | 35 words, low confidence, `text stops mid sentence` | fails on client-rendered docs |
| astralcodexten.com | 191 words, medium, flagged as headline-only | partial, flagged |
| news.ycombinator.com item | 68 words, flagged link heavy | partial, flagged |
| github.com repo page | 641 words, high confidence | works |

The pattern is consistent: static article HTML is fine, bot-blocking newspapers are not reachable at all, and anything rendered by JavaScript comes back empty or partial. Those failures are reported as failures, which is the point of the confidence field, but a reader who expects dogear to save a New York Times article should know it will not.

Other honest limits:

- Paywalled articles yield the public opening only, flagged as a teaser.
- PDFs, images and video are out of scope.
- Search is exact-token with porter stemming: no fuzzy matching, no synonyms, no ranking beyond bm25.
- The static demo on GitHub Pages ranks with a browser-side bm25 stand-in, not the SQLite index itself.
- No feed reader, no browser extension, no offline export. It is a service and a reader, nothing more.

## Deploy

Any host that gives a process and a disk works; SQLite needs the disk to survive restarts.

```
docker build -t dogear .
docker run -p 8000:8000 -v dogear-data:/data dogear
```

`DOGEAR_DB` sets the database path. On free tiers that wipe the filesystem on redeploy, mount a volume or the library resets.

## Licence

GPL-3.0-or-later for the application, LGPL-3.0-or-later for the reusable parts (`fetch.py`, `extract.py`, `store.py`) so they can be lifted into other projects. See `LICENSE` and `LICENSE.LGPL`. No MIT.
