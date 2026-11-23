# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/retrieval.py - for each file column, find the radar fields it might be (RETRIEVAL).

THE COURSE IDEAS USED HERE (Sprint 2, Parts 2 and 3)
    Retrieval        find the best matches for a query. The "query" is a column header, the "documents"
                     are our target fields (name, description, English and German synonyms).
    Keyword search   BM25 over the words of the synonyms. Exact words win.
    Similarity       the course's "vector similarity / search index" idea. Here the vectors are
                     character-trigram counts (so "Bestelldatum" is close to "bestelldatum" and to
                     "bestell datum"). This is NOT an embedding model.
    Hybrid search    keyword score + similarity score (+ an embedding score if you give an embedder).
                     The course: "use hybrid when you have mixed query types".
    Retrieval metrics precision@k / recall@k are measured in tests/radar/test_intake_retrieval.py.

WHY CANDIDATES AT ALL?
    The AI gets the top 3 candidates per column as HINTS. That is the RAG idea: give the model the
    relevant facts instead of hoping it remembers them. If the AI is unavailable, the top candidate
    alone is a usable no-AI fallback (and a baseline to measure the AI against).

TYPE CHECK
    A date field cannot be a column full of numbers. Candidates whose type does not fit the sample
    values are down-weighted (x0.25), which removes many silly matches.
"""

import math  # square root for the cosine
import re  # patterns
import unicodedata  # to remove accents
from collections import Counter  # counting trigrams
from functools import lru_cache  # build the index once

from rank_bm25 import BM25Okapi  # keyword search

from radar.intake.files import infer_type  # guess date / number / text from samples
from radar.intake.schema import TARGET_FIELDS  # the fields and their synonyms


def normalise(text: str) -> str:
    """lowercase, no accents, no punctuation: 'Stückpreis (EUR)' -> 'stuckpreis eur'."""
    text = (
        text.replace("ß", "ss").replace("ä", "a").replace("ö", "o").replace("ü", "u")
    )  # German letters first
    text = (
        unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    )  # strip other accents
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()  # keep letters and digits only


def _trigrams(text: str) -> Counter:
    """Count the 3-letter pieces of a text, padded with spaces: 'ab' -> '  a', ' ab', 'ab ', 'b  '."""
    padded = f"  {text}  "
    return Counter(padded[i : i + 3] for i in range(len(padded) - 2))


def _cosine(a: Counter, b: Counter) -> float:
    """Cosine similarity of two count vectors (0 = nothing in common, 1 = identical)."""
    if not a or not b:
        return 0.0
    dot = sum(a[k] * b[k] for k in a.keys() & b.keys())  # shared pieces
    return dot / (
        math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    )


@lru_cache  # the index is built once
def _index():
    """Build the search index: for every field its phrases, its trigram vectors and a BM25 index."""
    fields = list(TARGET_FIELDS)
    phrases = {
        f: [
            normalise(p)
            for p in [
                f.replace("_", " "),
                TARGET_FIELDS[f]["description"],
                *TARGET_FIELDS[f]["synonyms"],
            ]
        ]
        for f in fields
    }  # every phrase that can describe the field
    vectors = {
        f: [_trigrams(p) for p in phrases[f]] for f in fields
    }  # trigram vector of each phrase
    bm25 = BM25Okapi([" ".join(phrases[f]).split() for f in fields])  # BM25 over the words
    return fields, phrases, vectors, bm25


def candidates(
    header: str, samples: list[str] | None = None, top_k: int = 3, embedder=None
) -> list[tuple[str, float]]:
    """Return the best `top_k` (field, score) pairs for a column header, best first.

    embedder: optional function(list[str]) -> list[vector]. If given, an embedding score joins the mix
    (hybrid search). It was NOT used or tested with a real model in this project.
    """
    fields, phrases, vectors, bm25 = _index()
    query = normalise(header)
    if not query:
        return []
    query_vector = _trigrams(query)
    bm25_scores = bm25.get_scores(query.split())  # keyword score per field
    top_bm25 = max(bm25_scores) or 1.0  # to scale 0..1
    inferred = infer_type(samples or [])  # date / number / text from the example values
    scored = []
    for i, field in enumerate(fields):
        lexical = max(
            _cosine(query_vector, v) for v in vectors[field]
        )  # best trigram match over all phrases
        exact = 1.0 if query in phrases[field] else 0.0  # the header IS a known phrase
        prefix = _prefix_score(
            query, phrases[field]
        )  # abbreviations: 'vend' is the start of 'vendor'
        score = (
            0.45 * lexical + 0.2 * (bm25_scores[i] / top_bm25) + 0.2 * exact + 0.15 * prefix
        )  # hybrid of keyword + similarity
        if embedder is not None:  # optional embedding score
            q, docs = embedder([query]), embedder(phrases[field])
            score = 0.6 * score + 0.4 * max(_cosine_dense(q[0], d) for d in docs)
        needed = TARGET_FIELDS[field]["type"]  # the type this field wants
        fits = needed == "text" or needed == inferred or not samples  # text fields accept anything
        scored.append((field, score * (1.0 if fits else 0.25)))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return [(field, round(float(score), 3)) for field, score in scored[:top_k] if score > 0]


def _prefix_score(query: str, phrases: list[str]) -> float:
    """Share of the header's words (3+ letters) that are the START of a word in the field's phrases."""
    words = [w for w in query.split() if len(w) >= 3]
    if not words:
        return 0.0
    known = {w for phrase in phrases for w in phrase.split()}
    return sum(any(k.startswith(w) for k in known) for w in words) / len(words)


def _cosine_dense(a, b) -> float:
    """Cosine similarity of two ordinary number vectors (used for embeddings)."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0
