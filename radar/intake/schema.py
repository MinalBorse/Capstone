# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/schema.py - WHAT we want from an uploaded purchase-order file.

TWO THINGS LIVE HERE
    1. TARGET_FIELDS  the fields the radar understands, with plain descriptions and synonyms in English
                      and German (the way real ERP exports are named).
    2. The Pydantic models the AI must answer with (STRUCTURED OUTPUT, Sprint 1 Part 3):
       a fixed shape with allowed values, so the answer can be CHECKED by code.

THE "OUT" (Sprint 1 Part 3 prompting tips: "give the model an out")
    target_field may be None. The AI is told: if no field fits, answer None. Without this
    escape the AI is pushed to guess, and a wrong guess looks just as confident as a right one.
"""

from typing import Literal  # "only these values are allowed"

from pydantic import BaseModel, Field  # Pydantic = the schema layer

# type: what the VALUES should look like.  required: the radar cannot run without it.
TARGET_FIELDS = {
    "po_id": {
        "type": "text",
        "required": False,
        "description": "purchase order number",
        "synonyms": [
            "po number",
            "purchase order",
            "order no",
            "order number",
            "po",
            "bestellnummer",
            "bestellung",
            "bestell nr",
            "einkaufsbeleg",
            "ebeln",
            "belegnummer",
            "po id",
        ],
    },
    "vendor_id": {
        "type": "text",
        "required": True,
        "description": "vendor or supplier id",
        "synonyms": [
            "vendor id",
            "supplier",
            "supplier id",
            "vendor",
            "lieferant",
            "lieferantennummer",
            "lifnr",
            "kreditor",
            "supplier number",
            "vendor number",
            "vendor code",
        ],
    },
    "plant_id": {
        "type": "text",
        "required": False,
        "description": "plant or factory that ordered",
        "synonyms": ["plant", "werk", "site", "factory", "werks", "location", "plant code"],
    },
    "material_id": {
        "type": "text",
        "required": True,
        "description": "material or part id",
        "synonyms": [
            "material",
            "item",
            "part number",
            "sku",
            "article",
            "artikel",
            "materialnummer",
            "matnr",
            "teilenummer",
            "material number",
            "part no",
            "item number",
            "article number",
        ],
    },
    "order_date": {
        "type": "date",
        "required": True,
        "description": "date the order was placed",
        "synonyms": [
            "order date",
            "po date",
            "date ordered",
            "bestelldatum",
            "belegdatum",
            "created on",
            "erstellt am",
            "aedat",
            "ordered on",
            "document date",
        ],
    },
    "qty_ordered": {
        "type": "number",
        "required": False,
        "description": "ordered quantity",
        "synonyms": [
            "quantity",
            "qty",
            "order quantity",
            "menge",
            "bestellmenge",
            "ordered qty",
            "qty ordered",
            "ordered quantity",
            "amount ordered",
        ],
    },
    "unit_price": {
        "type": "number",
        "required": True,
        "description": "price per unit",
        "synonyms": [
            "price",
            "unit price",
            "net price",
            "preis",
            "einzelpreis",
            "nettopreis",
            "netpr",
            "stueckpreis",
            "price per unit",
            "purchase price",
            "cost per unit",
        ],
    },
    "promised_date": {
        "type": "date",
        "required": False,
        "description": "date the vendor promised to deliver",
        "synonyms": [
            "promised date",
            "delivery date",
            "due date",
            "confirmed date",
            "lieferdatum",
            "liefertermin",
            "wunschtermin",
            "eindat",
            "requested delivery",
            "confirmed delivery",
            "promise date",
        ],
    },
    "goods_receipt_date": {
        "type": "date",
        "required": False,
        "description": "date the goods really arrived",
        "synonyms": [
            "receipt date",
            "gr date",
            "goods receipt",
            "received date",
            "wareneingang",
            "wareneingangsdatum",
            "delivered on",
            "actual delivery",
            "date received",
            "goods receipt date",
        ],
    },
    "gr_posting_date": {
        "type": "date",
        "required": False,
        "description": "date the goods receipt was booked",
        "synonyms": ["posting date", "gr posting", "buchungsdatum", "booked on", "gr posting date"],
    },
    "qty_received": {
        "type": "number",
        "required": False,
        "description": "received quantity",
        "synonyms": [
            "received quantity",
            "qty received",
            "wareneingangsmenge",
            "gelieferte menge",
            "delivered quantity",
        ],
    },
}
FIELD_NAMES = tuple(TARGET_FIELDS)  # all field names, in a fixed order
REQUIRED_FIELDS = {
    name for name, spec in TARGET_FIELDS.items() if spec["required"]
}  # needed by every rule

# What each rule needs. The two rules that work on a purchase-order file:
RULE_NEEDS = {
    "PRICE_JUMP": {"vendor_id", "material_id", "order_date", "unit_price"},
    "LEADTIME_DRIFT": {"vendor_id", "material_id", "order_date", "goods_receipt_date"},
}

FieldName = Literal[
    FIELD_NAMES
]  # a Literal made from the names: only these words are valid answers


class ColumnMapping(BaseModel):
    """The AI's answer for ONE column of the file."""

    source_column: str  # the column name exactly as it appears in the file
    target_field: FieldName | None  # the radar field, or None = "no field fits" (the out)
    confidence: float = Field(ge=0, le=1)  # 0 to 1: how sure
    reason: str = Field(max_length=200)  # one short sentence: why


class MappingProposal(BaseModel):
    """The whole answer: one entry per column."""

    mappings: list[ColumnMapping]
