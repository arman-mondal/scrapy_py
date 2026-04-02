"""
examples/basic_usage.py - Demonstrates all major features of the webscraper library.
"""

# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 1: Simple single-page scrape
# ─────────────────────────────────────────────────────────────────────────────
from webscraper import Scraper, Parser

scraper = Scraper(delay=1.0)  # 1 second between requests
response = scraper.get("https://books.toscrape.com")

parser = Parser(response.text)
print("Page title:", parser.title())
print("All links:", parser.links(base_url="https://books.toscrape.com")[:5])


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 2: Extract structured data with rules
# ─────────────────────────────────────────────────────────────────────────────
data = parser.extract({
    "title": "title",
    "books": {"selector": "article.product_pod h3 a", "all": True},
    "prices": {"selector": ".price_color", "all": True},
})
print(data)


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 3: Fetch multiple URLs with rate limiting
# ─────────────────────────────────────────────────────────────────────────────
urls = [
    "https://books.toscrape.com/catalogue/page-1.html",
    "https://books.toscrape.com/catalogue/page-2.html",
    "https://books.toscrape.com/catalogue/page-3.html",
]
responses = scraper.fetch_many(urls)
print(f"Fetched {len(responses)} pages")


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 4: Full pipeline — scrape, parse, save in one call
# ─────────────────────────────────────────────────────────────────────────────
from webscraper import Pipeline, Storage

pipeline = Pipeline(
    scraper=Scraper(delay=1.5),
    storage=Storage("output"),
)

results = pipeline.run_paginated(
    url_template="https://books.toscrape.com/catalogue/page-{page}.html",
    start_page=1,
    end_page=3,
    extract_rules={
        "books": {"selector": "article.product_pod h3 a", "attr": "title", "all": True},
        "prices": {"selector": ".price_color", "all": True},
        "ratings": {"selector": "p.star-rating", "attr": "class", "all": True},
    },
    output_file="books.json",
    output_format="json",
)

print(f"Scraped {len(results)} pages of books")


# ─────────────────────────────────────────────────────────────────────────────
# EXAMPLE 5: Automated recurring scrape with Scheduler
# ─────────────────────────────────────────────────────────────────────────────
from webscraper import Scheduler, Storage

scheduler = Scheduler()
storage = Storage("output")

@scheduler.every(minutes=30, max_runs=48)  # Run every 30 min, 48 times = 24 hours
def scrape_prices():
    scraper = Scraper(delay=1)
    response = scraper.get("https://books.toscrape.com")
    parser = Parser(response.text)
    prices = parser.text(".price_color", all=True)
    storage.append_json(
        [{"prices": prices, "page": "home"}],
        filename="price_history.json"
    )
    print(f"Collected {len(prices)} prices")

# To start (blocking):
# scheduler.run()

# To start in background:
# scheduler.run(blocking=False)
# ... do other things ...
# scheduler.stop()

print("Scheduler set up. Call scheduler.run() to start.")
print("Job status:", scheduler.status())
