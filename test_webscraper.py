"""
tests/test_webscraper.py - Unit tests for the webscraper library.
"""

import json
import os
import tempfile
import pytest

# ── Parser tests ───────────────────────────────────────────────────────────────

from webscraper.parser import Parser

SAMPLE_HTML = """
<html>
<head>
    <title>Test Page</title>
    <meta name="description" content="A test page">
    <meta property="og:title" content="OG Title">
</head>
<body>
    <h1>Hello World</h1>
    <p class="price">$19.99</p>
    <p class="price">$29.99</p>
    <a href="/page1">Link 1</a>
    <a href="https://external.com/page">External</a>
    <a href="#anchor">Skip</a>
    <img src="/img/photo.jpg" alt="A photo">
    <table>
        <tr><th>Name</th><th>Age</th></tr>
        <tr><td>Alice</td><td>30</td></tr>
        <tr><td>Bob</td><td>25</td></tr>
    </table>
</body>
</html>
"""


def test_title():
    p = Parser(SAMPLE_HTML)
    assert p.title() == "Test Page"


def test_text_single():
    p = Parser(SAMPLE_HTML)
    assert p.text("h1") == "Hello World"


def test_text_all():
    p = Parser(SAMPLE_HTML)
    prices = p.text(".price", all=True)
    assert prices == ["$19.99", "$29.99"]


def test_text_missing():
    p = Parser(SAMPLE_HTML)
    assert p.text(".nonexistent") is None


def test_links():
    p = Parser(SAMPLE_HTML)
    links = p.links(base_url="https://example.com")
    assert "https://example.com/page1" in links
    assert "https://external.com/page" in links
    # Anchors should be excluded
    assert not any("#anchor" in l for l in links)


def test_images():
    p = Parser(SAMPLE_HTML)
    images = p.images(base_url="https://example.com")
    assert len(images) == 1
    assert images[0]["src"] == "https://example.com/img/photo.jpg"
    assert images[0]["alt"] == "A photo"


def test_table():
    p = Parser(SAMPLE_HTML)
    rows = p.table(0)
    assert len(rows) == 2
    assert rows[0] == {"Name": "Alice", "Age": "30"}
    assert rows[1] == {"Name": "Bob", "Age": "25"}


def test_meta():
    p = Parser(SAMPLE_HTML)
    meta = p.meta()
    assert meta["description"] == "A test page"


def test_og_data():
    p = Parser(SAMPLE_HTML)
    og = p.og_data()
    assert og["title"] == "OG Title"


def test_extract():
    p = Parser(SAMPLE_HTML)
    data = p.extract({
        "title": "h1",
        "prices": {"selector": ".price", "all": True},
    })
    assert data["title"] == "Hello World"
    assert data["prices"] == ["$19.99", "$29.99"]


# ── Storage tests ──────────────────────────────────────────────────────────────

from webscraper.storage import Storage


def test_save_and_load_json():
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = Storage(tmpdir)
        data = [{"name": "Alice", "score": 99}]
        storage.save_json(data, "test.json")
        loaded = storage.load_json("test.json")
        assert loaded == data


def test_append_json():
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = Storage(tmpdir)
        storage.save_json([{"id": 1}], "data.json")
        storage.append_json([{"id": 2}], "data.json")
        result = storage.load_json("data.json")
        assert len(result) == 2


def test_save_and_load_csv():
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = Storage(tmpdir)
        data = [{"name": "Bob", "age": "25"}, {"name": "Carol", "age": "32"}]
        storage.save_csv(data, "test.csv")
        loaded = storage.load_csv("test.csv")
        assert loaded[0]["name"] == "Bob"
        assert len(loaded) == 2


def test_deduplicate():
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = Storage(tmpdir)
        data = [{"id": "1", "v": "a"}, {"id": "1", "v": "b"}, {"id": "2", "v": "c"}]
        result = storage.deduplicate(data, key="id")
        assert len(result) == 2
        assert result[0]["v"] == "a"


# ── Scheduler tests ────────────────────────────────────────────────────────────

from webscraper.scheduler import Scheduler


def test_scheduler_run_once():
    scheduler = Scheduler()
    results = []

    @scheduler.every(seconds=0.01, max_runs=1)
    def my_job():
        results.append(1)

    import time
    time.sleep(0.05)
    scheduler.run_once()
    assert len(results) == 1


def test_scheduler_status():
    scheduler = Scheduler()

    @scheduler.every(seconds=60)
    def slow_job():
        pass

    status = scheduler.status()
    assert len(status) == 1
    assert status[0]["name"] == "slow_job"
    assert status[0]["run_count"] == 0


def test_scheduler_cancel():
    scheduler = Scheduler()

    @scheduler.every(seconds=60)
    def cancellable():
        pass

    scheduler.cancel("cancellable")
    assert not scheduler.jobs["cancellable"]._active


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
