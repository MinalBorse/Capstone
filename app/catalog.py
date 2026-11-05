"""
catalog.py - search the metric catalog (the knowledge base for agentic RAG).

RAG = Retrieval-Augmented Generation (Sprint 2): find the right text, then
give it to the AI so its answer is grounded in it.

AGENTIC RAG (Sprint 3, Part 1) means the AGENT decides:
  - WHETHER it needs to search (only for business terms it is unsure about)
  - WHAT to search for, and to search again with other words if needed
Here, searching is just one more tool the agent can choose: search_catalog.

THE CONCEPTS USED HERE
    RAG, step 1 "prepare"  -> load_catalog(): split the catalog into chunks (one per "## ")
    RAG, step 2 "retrieve" -> search(): find the best chunks for a query (BM25)
    Agentic RAG            -> tools.py's search_catalog lets the AGENT decide
                              when to call search(), and with which words   (Sprint 3, Part 1)
    Knowledge base         -> data/metric_catalog.md: 19 business definitions and policies

LIMITS (tested on 2026-11-04)
    Keyword search only finds the SAME words: "Rabatt" or "price reductions rules"
    do not find the discount policy. There are no embeddings and no hybrid search.
    The agent can partly fix this by searching again with other words.

How the search works: BM25 keyword search (Sprint 2, Part 2).
  - The catalog has few, short entries full of exact business words
    ("discount policy", "active customer"), which keyword search handles well.
  - It needs no embedding model and no API calls: free, fast and the same
    result every time.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from rank_bm25 import BM25Okapi

from app.config import CATALOG_PATH, CATALOG_RESULTS


@dataclass
class CatalogEntry:
    title: str  # the "## " heading, e.g. "Gross margin"
    text: str  # the lines under the heading


# Very common words that say nothing about the topic. Leaving them out keeps
# the search focused on the important words ("stop words").
STOP_WORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "was",
    "of",
    "in",
    "on",
    "for",
    "to",
    "and",
    "or",
    "what",
    "how",
    "does",
    "do",
    "we",
    "our",
    "my",
    "me",
    "it",
    "by",
    "with",
    "vs",
    "from",
    "this",
    "that",
    "be",
    "as",
    "at",
    "which",
    "mean",
    "means",
    "define",
}


def _words(text: str) -> list[str]:
    """Split text into lowercase words, without stop words.

    "What is the gross margin %?" -> ["gross", "margin"]
    """
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]


# RAG STEP 1 (prepare): read, split into chunks, and build the BM25 index.
@lru_cache  # remember the result: the file is read and indexed only once
def load_catalog() -> tuple[list[CatalogEntry], BM25Okapi | None]:
    """Read the catalog file, split it into entries, and build the search index.

    Step 1 of RAG (Sprint 2, Part 2): prepare the knowledge base by splitting
    it into chunks. Our chunks are the "## " sections.
    """
    if not CATALOG_PATH.exists():
        return [], None

    entries: list[CatalogEntry] = []
    current_title = None
    current_lines: list[str] = []

    for line in CATALOG_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):  # a new entry starts
            if current_title:
                entries.append(CatalogEntry(current_title, "\n".join(current_lines).strip()))
            current_title, current_lines = line[3:].strip(), []
        elif current_title:  # text belonging to the current entry
            current_lines.append(line)
    if current_title:  # do not forget the last entry
        entries.append(CatalogEntry(current_title, "\n".join(current_lines).strip()))

    # The title counts twice, so matching words in the title rank higher.
    documents = [_words(f"{e.title} {e.title} {e.text}") for e in entries]
    return entries, BM25Okapi(documents) if documents else None


# RAG STEP 2 (retrieve): score every chunk for the query, best first.
# Called by search_catalog_impl in tools.py (the AGENTIC part) and by the
# Metric catalog page.
def search(query: str, limit: int = CATALOG_RESULTS) -> list[tuple[CatalogEntry, float]]:
    """Return the best matching entries with their scores (best first).

    Entries with score 0 share no words with the query, so they are left out.
    """
    entries, index = load_catalog()
    if index is None:
        return []
    scores = index.get_scores(_words(query))
    ranked = sorted(zip(entries, scores, strict=True), key=lambda pair: pair[1], reverse=True)
    return [(entry, round(float(score), 2)) for entry, score in ranked[:limit] if score > 0]
