"""
pipeline.py - High-level pipeline that chains scraping, parsing, and storage.
"""

import logging
from typing import List, Dict, Any, Optional, Callable, Union

from .scraper import Scraper
from .parser import Parser
from .storage import Storage

logger = logging.getLogger(__name__)


class Pipeline:
    """
    High-level scraping pipeline that chains:
        URL list → Scraper → Parser → transform → Storage

    This is the easiest way to automate a repetitive scraping task.

    Example:
        pipeline = Pipeline(
            scraper=Scraper(delay=2),
            storage=Storage("output"),
        )

        results = pipeline.run(
            urls=["https://example.com/page/1", "https://example.com/page/2"],
            extract_rules={
                "title": "h1",
                "price": ".product-price",
                "description": {"selector": ".desc", "all": False},
            },
            output_file="products.json",
        )
    """

    def __init__(
        self,
        scraper: Optional[Scraper] = None,
        storage: Optional[Storage] = None,
    ):
        """
        Args:
            scraper: Scraper instance (creates default if None)
            storage: Storage instance (creates default './output' if None)
        """
        self.scraper = scraper or Scraper()
        self.storage = storage or Storage()
        self._results: List[Dict] = []

    def run(
        self,
        urls: List[str],
        extract_rules: Dict[str, Any],
        output_file: Optional[str] = None,
        output_format: str = "json",
        transform: Optional[Callable[[Dict], Optional[Dict]]] = None,
        dedupe_key: Optional[str] = None,
        add_metadata: bool = True,
    ) -> List[Dict]:
        """
        Run the full pipeline on a list of URLs.

        Args:
            urls: List of URLs to scrape
            extract_rules: Extraction rules dict passed to Parser.extract()
            output_file: Where to save results (auto-named if None)
            output_format: 'json' or 'csv'
            transform: Optional function(dict) → dict to modify each record.
                       Return None to skip a record.
            dedupe_key: Field name to deduplicate results on
            add_metadata: If True, add 'url' and 'scraped_at' fields to each record

        Returns:
            List of extracted record dicts
        """
        results = []

        for i, url in enumerate(urls):
            logger.info(f"[{i+1}/{len(urls)}] Processing {url}")
            try:
                response = self.scraper.get(url)
                parser = Parser(response.text)
                record = parser.extract(extract_rules)

                if add_metadata:
                    from datetime import datetime
                    record["url"] = url
                    record["scraped_at"] = datetime.now().isoformat()

                if transform:
                    record = transform(record)
                    if record is None:
                        logger.debug(f"Record from {url} skipped by transform()")
                        continue

                results.append(record)

            except Exception as e:
                logger.warning(f"Failed to process {url}: {e}")

        if dedupe_key:
            results = self.storage.deduplicate(results, key=dedupe_key)

        if results:
            if output_format == "csv":
                self.storage.save_csv(results, output_file)
            else:
                self.storage.save_json(results, output_file)

        self._results = results
        logger.info(f"Pipeline complete: {len(results)} records from {len(urls)} URLs.")
        return results

    def run_paginated(
        self,
        url_template: str,
        start_page: int,
        end_page: int,
        extract_rules: Dict[str, Any],
        output_file: Optional[str] = None,
        output_format: str = "json",
        transform: Optional[Callable[[Dict], Optional[Dict]]] = None,
        dedupe_key: Optional[str] = None,
    ) -> List[Dict]:
        """
        Scrape paginated content using a URL template with {page} placeholder.

        Args:
            url_template: URL with {page} placeholder, e.g. "https://site.com/items?page={page}"
            start_page: First page number
            end_page: Last page number (inclusive)
            extract_rules: Extraction rules dict
            output_file: Save file name
            output_format: 'json' or 'csv'
            transform: Optional transform function
            dedupe_key: Dedup field name

        Example:
            pipeline.run_paginated(
                url_template="https://books.toscrape.com/catalogue/page-{page}.html",
                start_page=1,
                end_page=5,
                extract_rules={"title": "h3 a", "price": ".price_color"},
            )
        """
        urls = [url_template.format(page=p) for p in range(start_page, end_page + 1)]
        return self.run(
            urls=urls,
            extract_rules=extract_rules,
            output_file=output_file,
            output_format=output_format,
            transform=transform,
            dedupe_key=dedupe_key,
        )

    @property
    def results(self) -> List[Dict]:
        """Access the results from the last pipeline run."""
        return self._results

    def __repr__(self):
        return f"Pipeline(scraper={self.scraper}, storage={self.storage}, results={len(self._results)})"
