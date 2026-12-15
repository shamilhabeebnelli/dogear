"""Pull the readable article out of a page, and say how much to trust the result."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import trafilatura
from lxml import html as lxml_html
from lxml.etree import ParserError

from .fetch import Page, canonical, site_of

PAYWALL_MARKERS = (
    "subscribe to continue", "to continue reading", "this article is for subscribers",
    "already a subscriber", "sign in to read", "subscribers only", "become a member",
    "reached your article limit", "register to continue", "premium content",
    "this content is available to subscribers",
)
COOKIE_MARKERS = (
    "we value your privacy", "accept all cookies", "manage your cookie",
    "this website uses cookies", "we use cookies", "cookie settings",
)
CHROME_HINTS = ("advertisement", "share this article", "related articles", "newsletter",
                "sign up for", "all rights reserved", "privacy policy", "terms of service")
MIN_WORDS = 60
GOOD_WORDS = 200
BLOCK_TAGS = ("article", "main", "div", "section", "td")


@dataclass
class Article:
    url: str
    final_url: str
    title: str
    byline: str
    site_name: str
    published: str
    text: str
    word_count: int
    link_density: float
    confidence: str
    method: str
    warnings: List[str] = field(default_factory=list)

    @property
    def canonical_url(self) -> str:
        return canonical(self.final_url or self.url)

    @property
    def excerpt(self) -> str:
        flat = re.sub(r"\s+", " ", self.text).strip()
        return flat[:280].rsplit(" ", 1)[0] + ("…" if len(flat) > 280 else "")


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9'’\-]+", text or ""))


def link_density(node) -> float:
    total = len((node.text_content() or "").strip())
    if not total:
        return 1.0
    linked = sum(len((a.text_content() or "").strip()) for a in node.iter("a"))
    return min(1.0, linked / total)


EDIT_MARKERS = {"[edit]", "[citation needed]", "[sic]", "edit"}


def _noise(line: str) -> bool:
    if line.lower() in EDIT_MARKERS:
        return True
    pipes = line.count("|")
    return pipes >= 4 and word_count(line) < 12


def _clean(text: str) -> str:
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in (text or "").splitlines()]
    kept = [line for line in lines if line and not _noise(line)]
    joined = "\n\n".join(kept)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def _meta(doc) -> Tuple[str, str, str, str]:
    def pick(*names: str) -> str:
        for name in names:
            for node in doc.xpath(f"//meta[@property='{name}']/@content | //meta[@name='{name}']/@content"):
                if node and node.strip():
                    return node.strip()
        return ""

    title = pick("og:title", "twitter:title") or (doc.findtext(".//title") or "").strip()
    byline = pick("author", "article:author", "og:article:author", "twitter:creator")
    published = pick("article:published_time", "og:published_time", "datePublished", "pubdate")
    site = pick("og:site_name", "application-name")
    return title, byline, published, site


def _best_block(doc) -> Optional[object]:
    best = None
    best_score = 0.0
    for tag in BLOCK_TAGS:
        for node in doc.iter(tag):
            text = node.text_content() or ""
            words = word_count(text)
            if words < MIN_WORDS:
                continue
            paragraphs = len(node.findall(".//p"))
            score = words * (1.0 - link_density(node)) * (1.0 + min(paragraphs, 20) / 20.0)
            if score > best_score:
                best, best_score = node, score
    return best


def _block_text(node) -> str:
    chunks = []
    for child in node.iter("p", "h2", "h3", "h4", "li", "blockquote", "pre"):
        piece = _clean(child.text_content())
        if word_count(piece) >= 3:
            chunks.append(piece)
    if not chunks:
        return _clean(node.text_content())
    seen = set()
    out = []
    for chunk in chunks:
        if chunk in seen:
            continue
        seen.add(chunk)
        out.append(chunk)
    return "\n\n".join(out)


def _trafilatura(html: str, recall: bool = False) -> str:
    try:
        data = trafilatura.bare_extraction(html, include_comments=False, include_tables=True,
                                           favor_recall=recall, with_metadata=False)
    except Exception:
        return ""
    if isinstance(data, dict):
        return _clean(data.get("text") or data.get("raw_text") or "")
    return _clean(getattr(data, "text", "") or "")


def prose_share(text: str) -> float:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    total = sum(word_count(line) for line in lines)
    if not total:
        return 0.0
    prose = sum(word_count(line) for line in lines
                if word_count(line) >= 8 and line.rstrip().endswith((".", "!", "?", '"', "”", ")", ":")))
    return prose / total


def _looks_like_chrome(text: str) -> bool:
    low = text.lower()
    return sum(1 for hint in CHROME_HINTS if hint in low) >= 3


def extract(page: Page, min_words: int = MIN_WORDS) -> Article:
    warnings: List[str] = []
    doc = None
    try:
        doc = lxml_html.fromstring(page.html)
    except (ParserError, ValueError):
        doc = None

    title = byline = published = site = ""
    page_text = ""
    density = 0.0
    page_density = 0.0
    block_text = ""
    if doc is not None:
        title, byline, published, site = _meta(doc)
        page_text = doc.text_content() or ""
        if doc.body is not None:
            page_density = link_density(doc.body)
        block = _best_block(doc)
        if block is not None:
            block_text = _block_text(block)
            density = link_density(block)

    primary = _trafilatura(page.html)
    text = primary
    method = "trafilatura"
    if word_count(primary) < min_words and word_count(block_text) > word_count(primary):
        text = block_text
        method = "largest-block"
    if word_count(text) < min_words:
        recalled = _trafilatura(page.html, recall=True)
        if word_count(recalled) > word_count(text):
            text = recalled
            method = "trafilatura-recall"
    if not text.strip() and page.content_type.startswith("text/plain"):
        text = _clean(page.html)
        method = "plain-text"

    words = word_count(text)
    low_page = (page_text or "").lower()
    low_text = (text or "").lower()

    if page.truncated:
        warnings.append("the page was larger than the fetch limit and was cut off")
    if any(marker in low_page for marker in COOKIE_MARKERS) and words < GOOD_WORDS:
        warnings.append("cookie or consent wall in the way: the visible text is mostly the notice")
    if any(marker in low_page for marker in PAYWALL_MARKERS) and words < GOOD_WORDS * 2:
        warnings.append("paywall or teaser: only the public opening was available")
    if words > 100 and prose_share(text) < 0.25:
        warnings.append("list or index page: most lines are headlines rather than sentences")
    if density > 0.45 or (page_density > 0.45 and words < 800):
        warnings.append("link heavy: this reads like a list or navigation page, not an article")
    if _looks_like_chrome(text):
        warnings.append("page furniture still in the text: share and related blocks survived")
    if (words and words < GOOD_WORDS and density <= 0.45
            and not text.rstrip().endswith((".", "!", "?", '"', "”", ")", ":"))):
        warnings.append("text stops mid sentence: the article is probably incomplete")
    if not words:
        warnings.append("nothing readable was found")
    if not title:
        title = (page.final_url or page.url)
    if not site:
        site = site_of(page.final_url or page.url)

    if words < min_words or any("paywall" in w or "nothing readable" in w for w in warnings):
        confidence = "low"
    elif warnings:
        confidence = "medium"
    else:
        confidence = "high"

    return Article(url=page.url, final_url=page.final_url or page.url, title=title.strip(),
                   byline=byline.strip(), site_name=site.strip(), published=published.strip(),
                   text=text.strip(), word_count=words, link_density=round(density, 3),
                   confidence=confidence, method=method, warnings=warnings)
