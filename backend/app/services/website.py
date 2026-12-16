"""Reads a public company website so the AI has real material to work from.

The server fetches URLs that users type in, so every hop is checked against private and internal
address ranges to avoid server-side request forgery.
"""

import ipaddress
import re
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

UA = "LeadscopeBot/1.0 (reads a public company page when its owner adds a lead)"
MAX_BYTES = 1_000_000
MAX_HOPS = 4
PAGE_CHARS = 3000
TOTAL_CHARS = 9000
LINK_HINTS = ("about", "service", "solution", "product", "what-we-do", "offer", "industr", "work", "case", "pricing")
SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".zip", ".mp4", ".webp", ".doc", ".docx", ".xls")


class WebsiteError(Exception):
    pass


@dataclass
class SiteSnapshot:
    url: str
    title: str = ""
    description: str = ""
    text: str = ""
    pages: list[str] = field(default_factory=list)


def normalize_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw or " " in raw:
        return ""
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    parsed = urlparse(raw)
    if not parsed.netloc or "." not in parsed.netloc:
        return ""
    return raw


def _is_public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return bool(infos)


def fetch_page(url: str) -> tuple[str, str]:
    """GET a page, following redirects manually so each hop is validated. Returns (final_url, html)."""
    with httpx.Client(timeout=10, follow_redirects=False, headers={"User-Agent": UA, "Accept": "text/html"}) as client:
        current = url
        for _ in range(MAX_HOPS + 1):
            parsed = urlparse(current)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise WebsiteError("Only http and https links can be read.")
            if not _is_public_host(parsed.hostname):
                raise WebsiteError("That address is not a public website.")
            with client.stream("GET", current) as resp:
                if resp.is_redirect:
                    loc = resp.headers.get("location")
                    if not loc:
                        raise WebsiteError("The site redirected without a destination.")
                    current = urljoin(current, loc)
                    continue
                if resp.status_code >= 400:
                    raise WebsiteError(f"The site answered with an error ({resp.status_code}).")
                ctype = resp.headers.get("content-type", "")
                if "html" not in ctype and "text" not in ctype:
                    raise WebsiteError("The address is not a web page.")
                chunks, size = [], 0
                for chunk in resp.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > MAX_BYTES:
                        break
                return current, b"".join(chunks).decode(resp.encoding or "utf-8", errors="ignore")
    raise WebsiteError("Too many redirects.")


def _clean(html: str) -> tuple[str, str, str, BeautifulSoup]:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)}) or soup.find(
        "meta", attrs={"property": "og:description"}
    )
    description = (meta.get("content") or "").strip() if meta else ""
    link_soup = BeautifulSoup(html, "html.parser")  # keep links before stripping nav
    for tag in soup(["script", "style", "noscript", "svg", "form", "nav", "footer", "iframe", "header"]):
        tag.decompose()
    parts: list[str] = []
    for el in soup.find_all(["h1", "h2", "h3", "p", "li"]):
        t = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
        if len(t) > 2:
            parts.append(t)
    seen, dedup = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            dedup.append(p)
    return title, description, "\n".join(dedup)[:PAGE_CHARS], link_soup


def _same_site(a: str, b: str) -> bool:
    strip = lambda h: (h or "").lower().removeprefix("www.")  # noqa: E731
    return strip(urlparse(a).hostname) == strip(urlparse(b).hostname)


def _candidate_links(base_url: str, soup: BeautifulSoup, limit: int = 3) -> list[str]:
    found: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base_url, href).split("#")[0]
        if not _same_site(base_url, absolute) or absolute.lower().endswith(SKIP_EXT):
            continue
        hay = (absolute + " " + a.get_text(" ", strip=True)).lower()
        if absolute.rstrip("/") == base_url.rstrip("/") or absolute in found:
            continue
        if any(h in hay for h in LINK_HINTS):
            found.append(absolute)
        if len(found) >= limit:
            break
    return found


def read_company_site(raw_url: str) -> SiteSnapshot:
    url = normalize_url(raw_url)
    if not url:
        raise WebsiteError("That does not look like a website address.")
    final_url, html = fetch_page(url)
    title, description, text, link_soup = _clean(html)
    snap = SiteSnapshot(url=final_url, title=title, description=description, text=text, pages=[final_url])
    chunks = [f"[{final_url}]\n{text}"]
    for link in _candidate_links(final_url, link_soup):
        if sum(len(c) for c in chunks) >= TOTAL_CHARS:
            break
        try:
            page_url, page_html = fetch_page(link)
        except (WebsiteError, httpx.HTTPError):
            continue
        _, _, page_text, _ = _clean(page_html)
        if page_text:
            chunks.append(f"[{page_url}]\n{page_text}")
            snap.pages.append(page_url)
    snap.text = "\n\n".join(chunks)[:TOTAL_CHARS]
    return snap


def read_single_page(raw_url: str, limit: int = 6000) -> str:
    """Text of exactly one public page (no crawling). Used for a link a prospect sent."""
    url = normalize_url(raw_url)
    if not url:
        raise WebsiteError("That does not look like a web address.")
    final_url, html = fetch_page(url)
    title, description, text, _ = _clean(html)
    return f"[{final_url}] {title}\n{description}\n{text}"[:limit]
