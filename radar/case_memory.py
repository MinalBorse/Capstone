# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/case_memory.py - search past alerts BY MEANING (embeddings and a vector database: ChromaDB).

    "a supplier keeps delivering later"  ->  the lead-time alerts of the past, although they share no words with the question

HOW IT WORKS
    1. Every alert becomes a short text: what happened, to whom, when, and the likely cause (case_text).
    2. An EMBEDDING MODEL turns each text into a list of numbers. Texts that MEAN the same get numbers that lie close together.
    3. ChromaDB stores the numbers in a folder on this computer and finds the closest ones to a question (search).

WHAT IT IS FOR, AND WHAT NOT
    For questions in a person's own words. An exact repeat (the same vendor and material again) needs no embeddings: a plain filter finds it.
    The NUMBERS in an answer never come from here: this only FINDS past alerts; the alert itself is read from the store as before.

PRIVACY AND PERMISSIONS
    The embedding model is the one that ships with ChromaDB and runs ON THIS COMPUTER: no text leaves it, and no key is needed.
    (The first use downloads the model, about 80 MB.) Every search is limited to the person's own department inside the database query.

IN TESTS a stand-in turns words into numbers by a fixed rule (stand_in_embed). It checks the plumbing and measures nothing, like the scripted model.
"""

import hashlib
import math
import re

from radar import config

COLLECTION = "alert_cases"
STAND_IN_SIZE = 256
KIND_WORDS = {
    "LEADTIME_DRIFT": "A vendor is delivering more slowly than before (lead time drift)",
    "MASTER_DATA_LEADTIME_GAP": "The planned lead time in the master data is wrong (master data gap)",
    "STOCK_COVER_BREACH": "Stock has fallen below the safety stock (stock below safety)",
    "SCRAP_SPIKE": "Too much scrap in production (scrap spike)",
    "PRICE_JUMP": "A vendor's price is above the usual price (price jump)",
    "MISSING_LEADTIME": "A planned lead time is missing in the master data",
}


def available() -> bool:
    """Is ChromaDB installed? (uv add chromadb)"""
    import importlib.util

    return importlib.util.find_spec("chromadb") is not None


def case_text(alert: dict, cause: str = "") -> str:
    """One alert as the short text that is embedded: the kind in plain words, the message, who and when, and the likely cause if known."""
    kind = KIND_WORDS.get(alert["alert_type"], alert["alert_type"].replace("_", " ").lower())
    parts = [
        f"{kind}.",
        str(alert["message"]),
        f"Subject: {alert['entity']}. Department: {alert['department']}. First detected {alert['first_detected']}.",
    ]
    if cause:
        parts.append(f"Likely cause: {cause}.")
    return " ".join(parts)


# --------------------------------------------------------------------------- turning text into numbers
def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def stand_in_embed(texts: list[str]) -> list[list[float]]:
    """NOT a model: each word adds one to a fixed place of a list of numbers. Texts with the same WORDS lie close together; texts that only MEAN the same do not."""
    vectors = []
    for text in texts:
        vector = [0.0] * STAND_IN_SIZE
        for word in _words(text):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % STAND_IN_SIZE] += 1.0  # noqa: S324  a fixed place for a word, not a security use
        length = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / length for v in vector])
    return vectors


_local_model = None


def local_embed(texts: list[str]) -> list[list[float]]:
    """The embedding model that ships with ChromaDB (all-MiniLM-L6-v2). It runs on this computer; the first use downloads it."""
    global _local_model
    if _local_model is None:
        from chromadb.utils import embedding_functions

        _local_model = embedding_functions.DefaultEmbeddingFunction()
    return [[float(x) for x in vector] for vector in _local_model(texts)]


def get_embedder(kind: str | None = None):
    """The function that turns texts into numbers: 'local' (the real model) or 'stand-in' (tests and the free run)."""
    return stand_in_embed if (kind or config.EMBEDDINGS) == "stand-in" else local_embed


# --------------------------------------------------------------------------- the vector database
def _collection(path=None):
    import chromadb

    folder = str(path or config.CASES_PATH)
    client = chromadb.PersistentClient(path=folder)
    return client.get_or_create_collection(
        COLLECTION, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )  # we give the numbers ourselves


def rebuild(alerts: list[dict], embed=None, causes: dict | None = None, path=None) -> int:
    """Put every alert into the vector database (an alert that is already there is replaced). Returns how many are stored."""
    if not alerts:
        return 0
    embed = embed or get_embedder()
    causes = causes or {}
    texts = [case_text(alert, causes.get(alert["alert_id"], "")) for alert in alerts]
    collection = _collection(path)
    collection.upsert(
        ids=[alert["alert_id"] for alert in alerts],
        documents=texts,
        embeddings=embed(texts),
        metadatas=[
            {
                "department": alert["department"],
                "alert_type": alert["alert_type"],
                "entity": alert["entity"],
                "first_detected": str(alert["first_detected"]),
                "message": str(alert["message"]),
                "severity": str(alert.get("severity", "")),
            }
            for alert in alerts
        ],
    )
    return collection.count()


def count(path=None) -> int:
    return _collection(path).count()


def search(
    query: str,
    department: str,
    k: int = 3,
    embed=None,
    before: str | None = None,
    exclude_id: str | None = None,
    path=None,
) -> list[dict]:
    """The past alerts that MEAN the same as the question, the closest first, from the person's own department only.

    `before` keeps only alerts first detected earlier than that day ('seen before?'); `exclude_id` leaves one alert out (the one being looked at)."""
    collection = _collection(path)
    if not query.strip() or collection.count() == 0:
        return []
    embed = embed or get_embedder()
    where = (
        None if department == "All" else {"department": department}
    )  # the limit is INSIDE the database query, not a filter afterwards
    found = collection.query(
        query_embeddings=embed([query]), n_results=min(collection.count(), k + 10), where=where
    )
    results = []
    for alert_id, meta, distance in zip(
        found["ids"][0], found["metadatas"][0], found["distances"][0], strict=True
    ):
        if alert_id == exclude_id or (before and str(meta["first_detected"]) >= str(before)):
            continue
        results.append(
            {"alert_id": alert_id, **meta, "similarity": round(1.0 - float(distance), 3)}
        )
    return results[:k]


def keyword_search(query: str, alerts: list[dict], department: str, k: int = 3) -> list[dict]:
    """The plain alternative the embeddings are compared with: rank the alerts by how many words they share with the question."""
    asked = set(_words(query))
    scored = []
    for alert in alerts:
        if department != "All" and alert["department"] != department:
            continue
        shared = len(asked & set(_words(case_text(alert))))
        scored.append((shared, alert))
    scored.sort(
        key=lambda pair: pair[0], reverse=True
    )  # a stable sort: ties keep the order they came in
    return [{**alert, "shared_words": shared} for shared, alert in scored[:k]]


def as_text(results: list[dict], question: str) -> str:
    """The results as text for the assistant and for people."""
    if not results:
        return "No past alert of your department means the same as this."
    lines = [
        f"Past alerts of your department that mean the same as '{question}' (found by meaning, the closest first):"
    ]
    for number, hit in enumerate(results, start=1):
        lines.append(
            f"{number}. {hit['first_detected']} · {hit['alert_id']} · {hit['message']} (similarity {hit['similarity']:.2f})"
        )
    lines.append(
        "Basis: a search by meaning over the stored alerts. It finds past cases; it proves nothing about a cause. Open an alert for its numbers."
    )
    return "\n".join(lines)
