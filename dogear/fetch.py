"""Get a page over HTTP and give back decoded HTML."""
from __future__ import annotations

import gzip
import socket
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

MAX_BYTES = 4 * 1024 * 1024
TIMEOUT = 15
USER_AGENT = "dogear/0.1 (+https://github.com/shamilhabeebnelli/dogear)"
TEXT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")


class FetchError(Exception):
    """The page could not be retrieved."""


@dataclass
class Page:
    url: str
    final_url: str
    status: int
    content_type: str
    html: str
    charset: str = "utf-8"
    truncated: bool = False

    @property
    def is_html(self) -> bool:
        return any(kind in self.content_type for kind in TEXT_TYPES)


def canonical(url: str) -> str:
    parts = urlsplit(url.strip())
    scheme = (parts.scheme or "https").lower()
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parts.port
    netloc = host if port in (None, 80, 443) else f"{host}:{port}"
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def site_of(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def absolutize(base: str, href: str) -> str:
    return urljoin(base, href)


def _decode(body: bytes, content_type: str) -> tuple[str, str]:
    charset = "utf-8"
    for chunk in content_type.split(";"):
        chunk = chunk.strip()
        if chunk.lower().startswith("charset="):
            charset = chunk.split("=", 1)[1].strip("\"' ")
    try:
        return body.decode(charset, errors="replace"), charset
    except LookupError:
        return body.decode("utf-8", errors="replace"), "utf-8"


def _decompress(body: bytes, encoding: str) -> bytes:
    encoding = (encoding or "").lower()
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding == "deflate":
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, -zlib.MAX_WBITS)
    return body


def fetch(url: str, timeout: int = TIMEOUT, max_bytes: int = MAX_BYTES,
          opener: Optional[urllib.request.OpenerDirector] = None) -> Page:
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    request = urllib.request.Request(target, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        "Accept-Language": "en;q=0.9,*;q=0.5",
        "Accept-Encoding": "gzip, deflate",
    })
    opener = opener or urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(max_bytes + 1)
            headers = response.headers
            final = response.geturl()
            status = response.status
    except urllib.error.HTTPError as exc:
        raise FetchError(f"the server answered {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"could not reach the site: {exc.reason}") from exc
    except socket.timeout as exc:
        raise FetchError("the site took too long to answer") from exc
    except (OSError, ValueError) as exc:
        raise FetchError(f"could not read the page: {exc}") from exc
    truncated = len(raw) > max_bytes
    body = _decompress(raw[:max_bytes], headers.get("Content-Encoding", ""))
    content_type = headers.get("Content-Type", "")
    text, charset = _decode(body, content_type)
    return Page(url=url, final_url=urldefrag(final)[0], status=status,
                content_type=content_type, html=text, charset=charset, truncated=truncated)
