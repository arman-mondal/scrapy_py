"""
parser.py - HTML parsing and data extraction utilities.
"""

import re
import logging
from typing import Optional, List, Dict, Any, Union
from urllib.parse import urljoin, urlparse

try:
    from bs4 import BeautifulSoup, Tag
except ImportError:
    raise ImportError("beautifulsoup4 is required: pip install beautifulsoup4 lxml")

logger = logging.getLogger(__name__)


class Parser:
    """
    HTML parser built on BeautifulSoup with helpers for common
    scraping tasks: extracting text, links, tables, images, metadata.
    """

    def __init__(self, html: str, parser: str = "lxml"):
        """
        Args:
            html: Raw HTML string
            parser: BeautifulSoup parser backend ('lxml', 'html.parser')
        """
        try:
            self.soup = BeautifulSoup(html, parser)
        except Exception:
            self.soup = BeautifulSoup(html, "html.parser")

    # ── Text extraction ────────────────────────────────────────────────────────

    def text(self, selector: str, all: bool = False) -> Union[str, List[str], None]:
        """
        Extract text from elements matching a CSS selector.

        Args:
            selector: CSS selector string
            all: If True, return list of all matches; else first match

        Returns:
            String, list of strings, or None
        """
        if all:
            return [el.get_text(strip=True) for el in self.soup.select(selector)]
        el = self.soup.select_one(selector)
        return el.get_text(strip=True) if el else None

    def title(self) -> Optional[str]:
        """Extract the page <title>."""
        tag = self.soup.find("title")
        return tag.get_text(strip=True) if tag else None

    def body_text(self) -> str:
        """Extract all visible body text."""
        for tag in self.soup(["script", "style", "noscript", "head"]):
            tag.decompose()
        return " ".join(self.soup.get_text(" ", strip=True).split())

    # ── Attribute extraction ───────────────────────────────────────────────────

    def attr(self, selector: str, attribute: str, all: bool = False) -> Union[str, List[str], None]:
        """
        Extract an attribute value from elements.

        Args:
            selector: CSS selector
            attribute: HTML attribute name (e.g. 'href', 'src', 'data-id')
            all: Return all matches if True

        Returns:
            Attribute value(s) or None
        """
        if all:
            return [el.get(attribute) for el in self.soup.select(selector) if el.get(attribute)]
        el = self.soup.select_one(selector)
        return el.get(attribute) if el else None

    # ── Links ──────────────────────────────────────────────────────────────────

    def links(self, base_url: str = "", selector: str = "a") -> List[str]:
        """
        Extract all hyperlinks from the page.

        Args:
            base_url: Base URL for resolving relative links
            selector: CSS selector for link elements

        Returns:
            List of absolute URLs
        """
        urls = []
        for tag in self.soup.select(selector):
            href = tag.get("href", "")
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            full_url = urljoin(base_url, href) if base_url else href
            urls.append(full_url)
        return list(dict.fromkeys(urls))  # deduplicate preserving order

    def links_with_text(self, base_url: str = "") -> List[Dict[str, str]]:
        """
        Extract links along with their anchor text.

        Returns:
            List of {"url": ..., "text": ...} dicts
        """
        results = []
        for tag in self.soup.select("a[href]"):
            href = tag.get("href", "")
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            full_url = urljoin(base_url, href) if base_url else href
            results.append({"url": full_url, "text": tag.get_text(strip=True)})
        return results

    # ── Images ─────────────────────────────────────────────────────────────────

    def images(self, base_url: str = "") -> List[Dict[str, str]]:
        """
        Extract all image URLs and alt text.

        Returns:
            List of {"src": ..., "alt": ...} dicts
        """
        results = []
        for img in self.soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if not src:
                continue
            full_src = urljoin(base_url, src) if base_url else src
            results.append({"src": full_src, "alt": img.get("alt", "")})
        return results

    # ── Tables ─────────────────────────────────────────────────────────────────

    def table(self, index: int = 0) -> List[Dict[str, str]]:
        """
        Parse an HTML table into a list of dicts (rows).

        Args:
            index: Which table on the page (0-based)

        Returns:
            List of row dicts with header keys
        """
        tables = self.soup.find_all("table")
        if index >= len(tables):
            logger.warning(f"Table index {index} not found (only {len(tables)} tables)")
            return []

        table = tables[index]
        rows = table.find_all("tr")
        if not rows:
            return []

        headers = [th.get_text(strip=True) for th in rows[0].find_all(["th", "td"])]
        data = []
        for row in rows[1:]:
            cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
            if cells:
                # Pad or trim to match header count
                cells = cells[:len(headers)] + [""] * (len(headers) - len(cells))
                data.append(dict(zip(headers, cells)))
        return data

    def all_tables(self) -> List[List[Dict[str, str]]]:
        """Parse all tables on the page."""
        return [self.table(i) for i in range(len(self.soup.find_all("table")))]

    # ── Meta / structured data ─────────────────────────────────────────────────

    def meta(self) -> Dict[str, str]:
        """
        Extract meta tags (name/property → content).

        Returns:
            Dict of meta tag values
        """
        data = {}
        for tag in self.soup.find_all("meta"):
            key = tag.get("name") or tag.get("property") or tag.get("http-equiv")
            value = tag.get("content")
            if key and value:
                data[key] = value
        return data

    def og_data(self) -> Dict[str, str]:
        """Extract Open Graph meta tags."""
        return {k.replace("og:", ""): v for k, v in self.meta().items() if k.startswith("og:")}

    # ── Custom extraction ──────────────────────────────────────────────────────

    def extract(self, rules: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract multiple fields at once using a rules dict.

        Args:
            rules: Dict mapping field names to extraction specs.
                   Each spec can be:
                   - A CSS selector string (returns first match text)
                   - A dict: {"selector": "...", "attr": "...", "all": bool}

        Example:
            parser.extract({
                "title": "h1",
                "price": {"selector": ".price", "all": False},
                "images": {"selector": "img", "attr": "src", "all": True},
            })

        Returns:
            Dict of extracted field values
        """
        result = {}
        for field, spec in rules.items():
            if isinstance(spec, str):
                result[field] = self.text(spec)
            elif isinstance(spec, dict):
                selector = spec.get("selector", "")
                attribute = spec.get("attr")
                get_all = spec.get("all", False)
                if attribute:
                    result[field] = self.attr(selector, attribute, all=get_all)
                else:
                    result[field] = self.text(selector, all=get_all)
        return result

    def __repr__(self):
        title = self.title() or "untitled"
        return f"Parser(title='{title}')"
