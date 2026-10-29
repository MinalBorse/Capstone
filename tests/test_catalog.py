"""
test_catalog.py - the metric catalog search (agentic RAG's retrieval part).
"""

from app import catalog
from app.tools import search_catalog_impl


def test_catalog_has_entries():
    entries, _ = catalog.load_catalog()
    titles = [e.title for e in entries]
    assert "Gross margin" in titles and "Discount policy" in titles


def test_search_finds_the_right_entry():
    assert catalog.search("discount policy approval")[0][0].title == "Discount policy"
    assert catalog.search("what is an active customer")[0][0].title == "Active customer"
    assert catalog.search("AOV")[0][0].title == "Average order value"


def test_search_with_no_matching_words_returns_nothing():
    assert catalog.search("zzzz qqqq") == []
    assert "No catalog entry matches" in search_catalog_impl("zzzz qqqq")
