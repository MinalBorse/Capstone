# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/similar_alert_queries.py - questions in a person's OWN words, each with the kind of alert it means.

Written on 2026-11-27 BEFORE the search by meaning existed. Each question deliberately avoids the words of the alert texts
("lead time", "safety stock", "scrap", "planned lead time"), because finding the same words is what a keyword search already does.
"""

QUERIES = [
    # (the question, the kind of alert it means)
    ("A supplier is taking longer and longer to deliver", "LEADTIME_DRIFT"),
    ("Shipments from one of our vendors keep arriving later than they used to", "LEADTIME_DRIFT"),
    ("Goods we ordered show up more slowly every month", "LEADTIME_DRIFT"),
    ("The system assumes a delivery duration that is far too short", "MASTER_DATA_LEADTIME_GAP"),
    ("Our settings say a few days but in reality it needs two weeks", "MASTER_DATA_LEADTIME_GAP"),
    (
        "The figure entered in the planning data does not match what really happens",
        "MASTER_DATA_LEADTIME_GAP",
    ),
    ("We are about to run out of a part in the warehouse", "STOCK_COVER_BREACH"),
    ("Inventory has dropped far under the buffer we keep", "STOCK_COVER_BREACH"),
    ("There is hardly anything left on the shelf of one item", "STOCK_COVER_BREACH"),
    ("Too many pieces of one product are being thrown away", "SCRAP_SPIKE"),
    ("The reject rate of a finished item has jumped", "SCRAP_SPIKE"),
    ("Waste in manufacturing is more than double the usual", "SCRAP_SPIKE"),
]
