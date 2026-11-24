"""
radar/glossary.py - search the department glossary (agentic RAG, one knowledge base per department).

THE COURSE IDEAS USED HERE
    RAG, step 1 "prepare"   (Sprint 2, Part 2): split a document into chunks.
                            Our chunks are the "## " sections of data/ebike_glossary.md.
    RAG, step 2 "retrieve"  (Sprint 2, Part 2): find the best chunks for a question.
                            BM25 keyword search (the Sprint 2 and 3 method).
    Agentic RAG             (Sprint 3, Part 1): the AGENT decides whether to search
                            and with which words (the search is just one more tool).
    A knowledge base per department: every entry says which departments may read it.
                            The search FILTERS before it ranks, so a Logistics user can
                            never get a Production-only entry, even by asking for it.

WHY BM25 AND NOT EMBEDDINGS?
    The entries are few and full of exact business words ("safety stock"), which
    keyword search handles well. It needs no model call: free, fast, identical
    every time. LIMIT: it only finds the SAME words (a German word for "stock"
    would find nothing). Embeddings with ChromaDB would fix that: see the README.
"""

import re  # split text into words
from dataclasses import dataclass  # a small record type
from functools import lru_cache  # remember the result of a function

from rank_bm25 import BM25Okapi  # the BM25 keyword search

from radar.config import DATA_DIR  # where the glossary file lives

GLOSSARY_PATH = DATA_DIR / "ebike_glossary.md"  # the knowledge base file

# Very common words that say nothing about the topic. Leaving them out keeps the search focused
# on the important words ("stop words"). (Moved here from the Sprint 3 metric catalog.)
STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "of", "in", "on", "for", "to", "and", "or", "what",
    "how", "does", "do", "we", "our", "my", "me", "it", "by", "with", "vs", "from", "this",
    "that", "be", "as", "at", "which", "mean", "means", "define",
}  # fmt: skip


def _words(text: str) -> list[str]:
    """Lowercase words without stop words: "What is the safety stock?" -> ["safety", "stock"]."""
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]


@dataclass
class GlossaryEntry:
    title: str  # the "## " heading
    departments: set  # who may read it, e.g. {"Purchasing", "Logistics"} or {"All"}
    text: str  # the definition


@lru_cache  # read and index the file only once
def load_glossary() -> list[GlossaryEntry]:
    """Read the glossary file and split it into entries (one per '## ' section)."""
    entries = []  # the answer
    title, lines = None, []  # the entry we are reading right now
    for line in GLOSSARY_PATH.read_text(encoding="utf-8").splitlines():  # every line of the file
        if line.startswith("## "):  # a new entry starts
            if title:
                entries.append(_make_entry(title, lines))  # save the previous one
            title, lines = line[3:].strip(), []  # start the new one
        elif title:  # a line that belongs to the current entry
            lines.append(line)
    if title:
        entries.append(_make_entry(title, lines))  # do not forget the last entry
    return entries


def _make_entry(title: str, lines: list[str]) -> GlossaryEntry:
    """Turn the lines under one heading into an entry, reading the 'Departments:' line."""
    departments = {"All"}  # default: everybody
    body = []  # the definition text
    for line in lines:
        if line.startswith("Departments:"):  # the access line
            departments = {d.strip() for d in line.split(":", 1)[1].split(",")}
        else:
            body.append(line)
    return GlossaryEntry(title, departments, "\n".join(body).strip())


def search(query: str, department: str, limit: int = 3) -> list[tuple[GlossaryEntry, float]]:
    """Return the best entries this department may read, with their scores (best first).

    department: "Purchasing", "Production", "Logistics" or "All" (all entries, for admins)
    """
    entries = [
        e
        for e in load_glossary()  # FILTER FIRST: only allowed entries are even ranked
        if department == "All" or "All" in e.departments or department in e.departments
    ]
    if not entries:
        return []  # nothing allowed
    index = BM25Okapi(
        [_words(f"{e.title} {e.title} {e.text}") for e in entries]
    )  # index the allowed ones
    scores = index.get_scores(_words(query))  # score every entry against the question
    ranked = sorted(zip(entries, scores, strict=True), key=lambda pair: pair[1], reverse=True)
    return [
        (entry, round(float(score), 2)) for entry, score in ranked[:limit] if score > 0
    ]  # drop zero scores
