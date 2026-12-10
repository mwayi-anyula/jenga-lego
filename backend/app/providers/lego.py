"""Official LEGO website provider (lego.com building instructions).

Looks up a set's building-instructions page at
``https://www.lego.com/<locale>/service/building-instructions/<set number>`` and reads the
booklet list (direct PDF links on ``lego.com/cdn/product-assets/product.bi.*.pdf``) and
basic metadata from the page. Requests are only made when a user searches or imports,
are rate limited, cached, and restricted to lego.com hosts.
"""
from __future__ import annotations

import html
import json
import logging
import re
from collections import deque
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from . import base
from .base import BookletInfo, ProviderError, SetInfo
from .http import BlockedUrlError, get_text

log = logging.getLogger(__name__)

SET_NUMBER_RE = re.compile(r"^\s*#?(\d{3,7})(?:-(\d{1,2}))?\s*$")
PDF_URL_RE = re.compile(r"https?://(?:www\.)?lego\.com/cdn/product-assets/product\.bi\.[a-z.]*pdf/[A-Za-z0-9_-]+\.pdf", re.I)
NEXT_DATA_RE = re.compile(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
META_RE = re.compile(r'<meta[^>]+(?:property|name)="([^"]+)"[^>]+content="([^"]*)"', re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
SUPPORTED_LOCALES = ("en-us", "en-gb", "de-de", "de-at", "de-ch")


def normalize_set_number(value: str) -> str | None:
    m = SET_NUMBER_RE.match(value or "")
    return m.group(1) if m else None


def parse_age(value: Any) -> tuple[str, float | None]:
    if value is None:
        return "", None
    text = str(value).strip()
    m = re.search(r"(\d+)(?:[.,](\d+)|\s*½)?", text)
    if not m:
        return text[:16], None
    age = float(m.group(1))
    if "½" in text or (m.group(2) and m.group(2).startswith("5")):
        age += 0.5
    label = text if "+" in text or "-" in text else f"{text}+"
    return label[:16], age


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    m = re.search(r"\d[\d.,]*", str(value))
    if not m:
        return None
    digits = re.sub(r"[.,]", "", m.group(0))
    try:
        return int(digits)
    except ValueError:
        return None


def _walk(node: Any):
    """Breadth-first walk over all dicts in a JSON tree, preserving document order."""
    queue = deque([node])
    while queue:
        cur = queue.popleft()
        if isinstance(cur, dict):
            yield cur
            queue.extend(cur.values())
        elif isinstance(cur, list):
            queue.extend(cur)


def _first(d: dict, keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, "", [], {}):
            return d[k]
    return None


def _image_url(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith("http"):
        return value
    if isinstance(value, dict):
        for k in ("url", "src", "imageUrl", "baseImgUrl"):
            v = value.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v
    return None


def _pdf_in(d: dict) -> str | None:
    for k in ("pdfUrl", "pdfLink", "downloadUrl", "url", "href", "link"):
        v = d.get(k)
        if isinstance(v, str) and PDF_URL_RE.fullmatch(v.strip()):
            return v.strip()
    pdf = d.get("pdf")
    if isinstance(pdf, dict):
        return _pdf_in(pdf)
    return None


def _clean_url(url: str) -> str:
    return url.replace("http://", "https://", 1).split("?")[0]


def parse_instructions_page(page_html: str, set_number: str, page_url: str) -> SetInfo:
    """Extract set metadata and booklets from a LEGO building-instructions page."""
    info = SetInfo(set_number=set_number, instructions_url=page_url, provider="lego", details_loaded=True)
    booklets: dict[str, BookletInfo] = {}

    data: Any = None
    m = NEXT_DATA_RE.search(page_html)
    if m:
        try:
            data = json.loads(html.unescape(m.group(1)) if m.group(1).lstrip().startswith("&") else m.group(1))
        except json.JSONDecodeError:
            data = None

    if data is not None:
        for d in _walk(data):
            pdf = _pdf_in(d)
            if pdf:
                url = _clean_url(pdf)
                if url in booklets:
                    continue
                seq = d.get("sequence") if isinstance(d.get("sequence"), dict) else {}
                number = _to_int(_first(seq, ("element", "current", "index"))) or _to_int(
                    _first(d, ("bookletNumber", "sequenceNumber", "index"))
                )
                desc = _first(d, ("description", "title", "name", "label")) or ""
                cover = _image_url(_first(d, ("coverImage", "image", "thumbnail", "frontpageInfo")))
                if not cover and isinstance(d.get("pdf"), dict):
                    cover = _image_url(_first(d["pdf"], ("coverImage", "image", "thumbnail")))
                size = _to_int(_first(d, ("downloadSize", "fileSize", "size")))
                booklets[url] = BookletInfo(
                    url=url,
                    booklet_number=number or 0,
                    description=str(desc)[:500] if isinstance(desc, str) else "",
                    cover_url=cover,
                    size_bytes=size,
                    additional=bool(d.get("isAdditionalInfoBooklet")),
                )

        # Metadata: prefer dicts that mention this set number.
        candidates = []
        for d in _walk(data):
            num = _first(d, ("setNumber", "productNumber", "productCode", "productId", "itemNumber", "id"))
            if num is not None and str(num).split("-")[0] == set_number:
                candidates.append(d)
        for d in candidates:
            if not info.name:
                name = _first(d, ("setName", "name", "productName", "title"))
                if isinstance(name, str):
                    info.name = html.unescape(name).strip()
            if not info.theme:
                theme = _first(d, ("themeName", "theme", "primaryTheme"))
                if isinstance(theme, dict):
                    theme = _first(theme, ("name", "title"))
                if isinstance(theme, str):
                    info.theme = theme.strip()
            if not info.subtheme:
                sub = _first(d, ("subthemeName", "subTheme", "subtheme"))
                if isinstance(sub, dict):
                    sub = _first(sub, ("name", "title"))
                if isinstance(sub, str):
                    info.subtheme = sub.strip()
            if info.year is None:
                info.year = _to_int(_first(d, ("year", "launchYear", "releaseYear")))
            if info.pieces is None:
                info.pieces = _to_int(_first(d, ("pieceCount", "pieces", "numberOfPieces", "pieceCountText")))
            if not info.age_label:
                info.age_label, info.age_min = parse_age(_first(d, ("ageRange", "age", "ages", "ageText")))
            if not info.image_url:
                info.image_url = _image_url(_first(d, ("setImage", "primaryImage", "image", "productImage", "imageUrl", "baseImgUrl")))
            if not info.description:
                desc = _first(d, ("headlineText", "description", "featuresText"))
                if isinstance(desc, str):
                    info.description = re.sub(r"<[^>]+>", "", html.unescape(desc)).strip()[:4000]

    # Fallback: regex PDF links anywhere in the page.
    if not booklets:
        for url in dict.fromkeys(PDF_URL_RE.findall(page_html)):
            url = _clean_url(url)
            booklets.setdefault(url, BookletInfo(url=url))

    metas = {k.lower(): html.unescape(v) for k, v in META_RE.findall(page_html)}
    if not info.image_url:
        img = metas.get("og:image")
        if img and img.startswith("http"):
            info.image_url = img
    if not info.name:
        title = metas.get("og:title")
        if not title:
            tm = TITLE_RE.search(page_html)
            title = html.unescape(tm.group(1)).strip() if tm else ""
        title = re.sub(r"\s*[|–-]\s*(Building Instructions|Bauanleitungen|LEGO.*)$", "", title or "", flags=re.I).strip()
        title = re.sub(rf"^{set_number}\s*[-:]?\s*", "", title).strip()
        info.name = title

    ordered = sorted(booklets.values(), key=lambda b: (b.additional, b.booklet_number or 999))
    total = len([b for b in ordered if not b.additional])
    for i, b in enumerate(ordered, start=1):
        if not b.booklet_number:
            b.booklet_number = i
        if b.additional:
            b.name = f"Additional information {i}"
        else:
            b.name = f"Booklet {b.booklet_number}" + (f" / {total}" if total > 1 else "")
    info.booklets = ordered
    return info


def parse_search_page(page_html: str, locale: str) -> list[SetInfo]:
    """Extract product hits (number, name, image) from a lego.com search results page."""
    results: dict[str, SetInfo] = {}
    m = NEXT_DATA_RE.search(page_html)
    if m:
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError:
            data = None
        if data is not None:
            for d in _walk(data):
                code = _first(d, ("productCode", "setNumber", "productNumber"))
                name = _first(d, ("name", "setName", "productName"))
                num = normalize_set_number(str(code)) if code is not None else None
                if num and isinstance(name, str) and num not in results:
                    img = _image_url(_first(d, ("primaryImage", "baseImgUrl", "image", "imageUrl")))
                    variant = d.get("variant") if isinstance(d.get("variant"), dict) else {}
                    attrs = variant.get("attributes") if isinstance(variant.get("attributes"), dict) else {}
                    age_label, age_min = parse_age(_first(attrs, ("ageRange",)))
                    results[num] = SetInfo(
                        set_number=num,
                        name=html.unescape(name).strip(),
                        image_url=img,
                        pieces=_to_int(_first(attrs, ("pieceCount",))),
                        age_label=age_label,
                        age_min=age_min,
                        provider="lego",
                        instructions_url=instructions_url(num, locale),
                    )
    if not results:
        for slug, num in re.findall(r'/product/([a-z0-9-]+?)-(\d{4,7})["?/]', page_html):
            if num not in results:
                results[num] = SetInfo(
                    set_number=num,
                    name=slug.replace("-", " ").title(),
                    provider="lego",
                    instructions_url=instructions_url(num, locale),
                )
    return list(results.values())


CATEGORY_A_RE = re.compile(r"<a\b([^>]*\bdata-test=\"product-overview-category-[^\"]*\"[^>]*)>(.*?)</a>", re.S | re.I)
HREF_RE = re.compile(r'\bhref="([^"]*)"', re.I)
LOCALE_PREFIX_RE = re.compile(r"^(?:https?://(?:www\.)?lego\.com)?/[a-z]{2}-[a-z]{2}/", re.I)


def category_slug(href: str) -> str:
    path = LOCALE_PREFIX_RE.sub("", html.unescape(href).split("?")[0].split("#")[0]).strip("/")
    return path.lower()[:255]


def parse_product_categories(page_html: str) -> list[dict]:
    """Shop categories shown on a lego.com product page ("Shop more like this")."""
    out: dict[str, dict] = {}
    for attrs, inner in CATEGORY_A_RE.findall(page_html):
        href = HREF_RE.search(attrs)
        name = re.sub(r"<[^>]+>", "", html.unescape(inner)).strip()
        if not href or not name:
            continue
        slug = category_slug(href.group(1))
        if slug and slug not in out:
            out[slug] = {"name": name[:128], "slug": slug}
    return list(out.values())


def find_product_url(page_html: str, set_number: str) -> str | None:
    m = re.search(rf'(?:https://www\.lego\.com)?(/[a-z]{{2}}-[a-z]{{2}}/product/[a-z0-9-]*?-?{set_number})(?=["?#/\s])', page_html, re.I)
    return f"https://www.lego.com{m.group(1)}" if m else None


def instructions_url(set_number: str, locale: str) -> str:
    return f"https://www.lego.com/{locale}/service/building-instructions/{quote(set_number)}"


class LegoProvider:
    name = "lego"
    label = "LEGO.com"

    def is_allowed_download(self, url: str) -> bool:
        try:
            p = urlparse(url)
        except ValueError:
            return False
        host = (p.hostname or "").lower()
        return p.scheme == "https" and (host == "lego.com" or host.endswith(".lego.com"))

    @staticmethod
    def _locale(locale: str) -> str:
        locale = (locale or "en-us").lower()
        return locale if locale in SUPPORTED_LOCALES else "en-us"

    def _fetch(self, url: str) -> str:
        try:
            status, text = get_text(url, self.is_allowed_download)
        except BlockedUrlError as exc:
            raise ProviderError(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Could not reach lego.com: {exc.__class__.__name__}: {exc}") from exc
        if status == 404:
            return ""
        if status == 429:
            raise ProviderError("lego.com is rate limiting requests (HTTP 429). Please wait a few minutes and try again.")
        if status in (401, 403):
            raise ProviderError(f"lego.com refused the request (HTTP {status}).")
        if status >= 400:
            raise ProviderError(f"lego.com returned HTTP {status}.")
        return text

    def get_set(self, set_number: str, locale: str) -> SetInfo | None:
        num = normalize_set_number(set_number)
        if not num:
            return None
        url = instructions_url(num, self._locale(locale))
        page = self._fetch(url)
        if not page:
            return None
        info = parse_instructions_page(page, num, url)
        if not info.booklets and not info.name:
            return None
        # The shop-page link is free to pick up here; categories are fetched separately
        # (get_categories) so a slow shop page never delays discovering or importing.
        info.product_url = find_product_url(page, num)
        return info

    def get_categories(self, set_number: str, locale: str, product_url: str | None = None) -> tuple[str | None, list[dict]]:
        """Read a set's shop categories from its LEGO.com product page. Raises ProviderError."""
        num = normalize_set_number(set_number)
        if not num:
            return None, []
        loc = self._locale(locale)
        if not product_url:
            page = self._fetch(instructions_url(num, loc))
            product_url = find_product_url(page, num) if page else None
        if not product_url:
            search = self._fetch(f"https://www.lego.com/{loc}/search?q={num}")
            product_url = find_product_url(search, num) if search else None
        if not product_url:
            return None, []
        product = self._fetch(product_url)
        return product_url, parse_product_categories(product) if product else []

    def search(self, query: str, locale: str) -> list[SetInfo]:
        query = (query or "").strip()
        if not query:
            return []
        num = normalize_set_number(query)
        if num:
            info = self.get_set(num, locale)
            return [info] if info else []
        loc = self._locale(locale)
        page = self._fetch(f"https://www.lego.com/{loc}/search?q={quote(query)}")
        return parse_search_page(page, loc) if page else []


base.register(LegoProvider())
