"""
scraper.py - Core HTTP fetching engine with retries, rate limiting, and session management.
"""

import time
import random
import logging
from typing import Optional, Dict, List, Union
from urllib.parse import urljoin, urlparse

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
except ImportError:
    raise ImportError("requests is required: pip install requests")

logger = logging.getLogger(__name__)


class Scraper:
    """
    Core web scraper with built-in:
    - Automatic retries with exponential backoff
    - Rate limiting (delay between requests)
    - Rotating User-Agents
    - Session management
    - Proxy support
    """

    DEFAULT_USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/119.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/118.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/605.1.15 Safari/605.1.15",
    ]

    def __init__(
        self,
        delay: float = 1.0,
        delay_jitter: float = 0.5,
        retries: int = 3,
        timeout: int = 30,
        headers: Optional[Dict] = None,
        proxies: Optional[Dict] = None,
        rotate_user_agents: bool = True,
        verify_ssl: bool = True,
    ):
        """
        Args:
            delay: Seconds to wait between requests (default: 1.0)
            delay_jitter: Random extra delay to add (0 to jitter seconds)
            retries: Number of automatic retries on failure
            timeout: Request timeout in seconds
            headers: Custom headers to include
            proxies: Dict of proxies e.g. {"http": "...", "https": "..."}
            rotate_user_agents: Randomly rotate User-Agent headers
            verify_ssl: Whether to verify SSL certificates
        """
        self.delay = delay
        self.delay_jitter = delay_jitter
        self.timeout = timeout
        self.proxies = proxies
        self.rotate_user_agents = rotate_user_agents
        self.verify_ssl = verify_ssl
        self._last_request_time = 0
        self._request_count = 0

        # Set up session with retry logic
        self.session = requests.Session()

        retry_strategy = Retry(
            total=retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        # Set default headers
        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        })

        if headers:
            self.session.headers.update(headers)

    def _apply_rate_limit(self):
        """Enforce delay between requests."""
        elapsed = time.time() - self._last_request_time
        wait = self.delay + random.uniform(0, self.delay_jitter) - elapsed
        if wait > 0:
            logger.debug(f"Rate limiting: sleeping {wait:.2f}s")
            time.sleep(wait)

    def _get_headers(self) -> Dict:
        """Get headers, optionally with a rotated User-Agent."""
        headers = {}
        if self.rotate_user_agents:
            headers["User-Agent"] = random.choice(self.DEFAULT_USER_AGENTS)
        return headers

    def get(self, url: str, params: Optional[Dict] = None, **kwargs) -> requests.Response:
        """
        Perform a GET request with rate limiting and retries.

        Args:
            url: Target URL
            params: Query string parameters
            **kwargs: Extra arguments passed to requests.get

        Returns:
            requests.Response object
        """
        self._apply_rate_limit()
        headers = self._get_headers()

        logger.info(f"GET {url}")
        response = self.session.get(
            url,
            params=params,
            headers=headers,
            timeout=self.timeout,
            proxies=self.proxies,
            verify=self.verify_ssl,
            **kwargs,
        )
        response.raise_for_status()
        self._last_request_time = time.time()
        self._request_count += 1
        return response

    def post(self, url: str, data: Optional[Dict] = None, json: Optional[Dict] = None, **kwargs) -> requests.Response:
        """
        Perform a POST request with rate limiting and retries.

        Args:
            url: Target URL
            data: Form data
            json: JSON body
            **kwargs: Extra arguments passed to requests.post

        Returns:
            requests.Response object
        """
        self._apply_rate_limit()
        headers = self._get_headers()

        logger.info(f"POST {url}")
        response = self.session.post(
            url,
            data=data,
            json=json,
            headers=headers,
            timeout=self.timeout,
            proxies=self.proxies,
            verify=self.verify_ssl,
            **kwargs,
        )
        response.raise_for_status()
        self._last_request_time = time.time()
        self._request_count += 1
        return response

    def fetch_many(self, urls: List[str], **kwargs) -> List[requests.Response]:
        """
        Fetch multiple URLs sequentially with rate limiting.

        Args:
            urls: List of URLs to fetch
            **kwargs: Extra arguments passed to get()

        Returns:
            List of Response objects (failed ones are skipped with a warning)
        """
        results = []
        for i, url in enumerate(urls):
            try:
                logger.info(f"Fetching {i+1}/{len(urls)}: {url}")
                resp = self.get(url, **kwargs)
                results.append(resp)
            except requests.RequestException as e:
                logger.warning(f"Failed to fetch {url}: {e}")
        return results

    def crawl(self, start_url: str, max_pages: int = 10, same_domain: bool = True) -> List[requests.Response]:
        """
        Simple crawler: starts at a URL and follows links up to max_pages.

        Args:
            start_url: Starting URL
            max_pages: Maximum number of pages to crawl
            same_domain: Only follow links on the same domain

        Returns:
            List of Response objects
        """
        from .parser import Parser

        visited = set()
        queue = [start_url]
        results = []
        base_domain = urlparse(start_url).netloc

        while queue and len(results) < max_pages:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)

            try:
                resp = self.get(url)
                results.append(resp)

                # Find links and add to queue
                parser = Parser(resp.text)
                links = parser.links(base_url=url)
                for link in links:
                    if link not in visited:
                        if same_domain and urlparse(link).netloc != base_domain:
                            continue
                        queue.append(link)
            except Exception as e:
                logger.warning(f"Crawl error on {url}: {e}")

        return results

    @property
    def request_count(self) -> int:
        """Total number of requests made."""
        return self._request_count

    def __repr__(self):
        return f"Scraper(delay={self.delay}s, requests_made={self._request_count})"
