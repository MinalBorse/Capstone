"""
catalog.py - the fixed master data of the made-up e-bike component maker.

WHY A SEPARATE FILE
    generate.py runs the factory simulation. This file only holds the "facts"
    that never change: which materials exist, what each product is made of,
    which vendor sells what, and WHICH PROBLEMS we plant in each dataset.
    Keeping facts apart from logic makes both files easy to read.

ALL DATA IS MADE UP. Names and numbers are invented. The table and field ideas
are SAP-style (materials, bill of materials, purchase orders, production orders)
but no real SAP data or SAP content is used.

THE 3 LEVELS OF THE BILL OF MATERIALS (BOM)
    Finished product (FIN)   e.g. F01 Drive unit
        -> Sub-assembly (SUB) e.g. S01 Motor stator
            -> Raw material (RAW) e.g. R02 Copper winding wire
"""

# ---------------------------------------------------------------------------
# Plants (factories)
# ---------------------------------------------------------------------------
PLANTS = [  # (plant_id, plant_name)
    ("P1", "Plant North"),  # plant 1
    ("P2", "Plant South"),  # plant 2
    ("P3", "Plant East"),  # plant 3
]

# ---------------------------------------------------------------------------
# Vendors (suppliers): 10 made-up companies
# ---------------------------------------------------------------------------
VENDORS = [  # (vendor_id, vendor_name, country)
    ("V01", "Vendor 01 Magnetics", "DE"),
    ("V02", "Vendor 02 Metals", "PL"),
    ("V03", "Vendor 03 Bearings", "DE"),
    ("V04", "Vendor 04 Cells", "CN"),
    ("V05", "Vendor 05 Plastics", "CZ"),
    ("V06", "Vendor 06 Chips", "TW"),
    ("V07", "Vendor 07 Boards", "CN"),
    ("V08", "Vendor 08 Displays", "KR"),
    ("V09", "Vendor 09 Wiring", "RO"),
    ("V10", "Vendor 10 Wheels", "IT"),
]

# ---------------------------------------------------------------------------
# Raw materials: id -> (name, unit, vendor_id, base_price_eur, base_lead_days)
# Every raw material has ONE vendor, to keep cause and effect easy to follow.
# ---------------------------------------------------------------------------
RAW_MATERIALS = {
    "R01": ("Magnet set", "set", "V01", 18.0, 21),
    "R02": ("Copper winding wire", "kg", "V01", 9.5, 14),
    "R03": ("Steel shaft", "pcs", "V02", 4.2, 10),
    "R04": ("Aluminium housing blank", "pcs", "V02", 6.8, 14),
    "R05": ("Bearing", "pcs", "V03", 1.9, 12),
    "R06": ("Battery cell", "pcs", "V04", 3.1, 25),
    "R07": ("Cell holder", "pcs", "V05", 0.6, 9),
    "R08": ("BMS control chip", "pcs", "V06", 2.4, 28),
    "R09": ("Connector set", "set", "V05", 1.3, 8),
    "R10": ("PCB blank", "pcs", "V07", 2.0, 16),
    "R11": ("LCD panel", "pcs", "V08", 7.5, 22),
    "R12": ("Wire harness", "pcs", "V09", 2.8, 12),
    "R13": ("Rim blank", "pcs", "V10", 5.5, 15),
    "R14": ("Spoke set", "set", "V10", 2.2, 11),
    "R15": ("Hub shell", "pcs", "V03", 3.6, 13),
    "R16": ("Fastener kit", "kit", "V09", 0.9, 6),
    "R17": ("Frame tube set", "set", "V02", 14.0, 18),
    "R18": ("Paint and finish", "l", "V07", 3.4, 7),
}

# ---------------------------------------------------------------------------
# Sub-assemblies: id -> (name, {component_id: quantity per 1 sub-assembly})
# ---------------------------------------------------------------------------
SUB_ASSEMBLIES = {
    "S01": ("Motor stator", {"R02": 0.6, "R03": 1}),
    "S02": ("Motor rotor", {"R01": 1, "R03": 1, "R05": 2}),
    "S03": ("Cell module", {"R06": 20, "R07": 20, "R09": 1}),
    "S04": ("Control board", {"R08": 1, "R10": 1, "R09": 1}),
    "S05": ("Display module", {"R11": 1, "R10": 1, "R12": 1}),
    "S06": ("Wheel", {"R13": 1, "R14": 1, "R15": 1}),
    "S07": ("Frame weldment", {"R17": 1}),
    "S08": ("Housing", {"R04": 1}),
}

# ---------------------------------------------------------------------------
# Finished products: id -> dict of facts
#   parts      -> {component_id: quantity per 1 finished unit}
#   plant      -> which factory makes it
#   key_raw    -> the raw material whose batch we track for quality problems
#   base_units -> normal units produced per working day
#   base_scrap -> normal share of units that are scrapped (0.02 = 2%)
#   labour_h / machine_h -> hours needed per unit (for conversion cost)
# ---------------------------------------------------------------------------
FINISHED_PRODUCTS = {
    "F01": {
        "name": "Drive unit",
        "plant": "P1",
        "key_raw": "R01",
        "base_units": 60,
        "base_scrap": 0.020,
        "labour_h": 0.30,
        "machine_h": 0.20,
        "parts": {"S01": 1, "S02": 1, "S08": 1, "R16": 1},
    },
    "F02": {
        "name": "Battery pack",
        "plant": "P2",
        "key_raw": "R06",
        "base_units": 70,
        "base_scrap": 0.020,
        "labour_h": 0.25,
        "machine_h": 0.15,
        "parts": {"S03": 1, "R16": 1},
    },
    "F03": {
        "name": "Controller",
        "plant": "P2",
        "key_raw": "R08",
        "base_units": 90,
        "base_scrap": 0.020,
        "labour_h": 0.15,
        "machine_h": 0.10,
        "parts": {"S04": 1, "S08": 1, "R16": 1},
    },
    "F04": {
        "name": "Display",
        "plant": "P3",
        "key_raw": "R11",
        "base_units": 80,
        "base_scrap": 0.020,
        "labour_h": 0.10,
        "machine_h": 0.08,
        "parts": {"S05": 1, "R16": 1},
    },
    "F05": {
        "name": "Wheel set",
        "plant": "P3",
        "key_raw": "R13",
        "base_units": 50,
        "base_scrap": 0.020,
        "labour_h": 0.40,
        "machine_h": 0.25,
        "parts": {"S06": 2, "R16": 1},
    },
    "F06": {
        "name": "Frame kit",
        "plant": "P1",
        "key_raw": "R17",
        "base_units": 40,
        "base_scrap": 0.020,
        "labour_h": 0.50,
        "machine_h": 0.30,
        "parts": {"S07": 1, "R18": 1, "R16": 1},
    },
}

# Hourly costs for the conversion cost (labour and machine), in euros per hour.
LABOUR_RATE = 35.0
MACHINE_RATE = 60.0

# ---------------------------------------------------------------------------
# The simulation window. Day 0 is START_DATE. We simulate 457 days (15 months).
# The first ~90 days are "history" for the detectors, with NO incident at all:
# that is the CLEAN WINDOW used to count false alarms.
# ---------------------------------------------------------------------------
START_DATE = (2025, 7, 1)  # year, month, day
TOTAL_DAYS = 457  # until 2026-09-30

# ---------------------------------------------------------------------------
# The planted incidents. Two plans: "dev" (we build and tune on it) and
# "heldout" (different parts and dates; used ONCE at the end, never tuned on).
# Every number is a "day number": 0 = START_DATE.
#
# I1 SUPPLIER_LEADTIME_DRIFT  a vendor slowly gets `extra_days` slower
# I2 SCRAP_SPIKE              a bad batch of one raw material raises scrap
# I3 DEMAND_SURGE             demand for one product jumps, raw stock runs short
# I4 PRICE_JUMP               a vendor raises the price of one material
# I5 MASTER_DATA_LEADTIME     someone types a wrong planned lead time in master data
# ---------------------------------------------------------------------------
INCIDENT_PLANS = {
    "dev": {
        "I1": {"vendor": "V04", "start_day": 150, "ramp_days": 21, "extra_days": 9},
        "I2": {"material": "R08", "vendor": "V06", "recv_from_day": 200, "recv_to_day": 214},
        "I3": {"product": "F05", "start_day": 270, "length_days": 21, "factor": 1.7},
        "I4": {"material": "R10", "vendor": "V07", "start_day": 330, "pct": 0.14},
        "I5": {"material": "R04", "plant": "P1", "start_day": 240, "wrong_days": 3},
    },
    "heldout": {
        "I1": {"vendor": "V08", "start_day": 165, "ramp_days": 21, "extra_days": 9},
        "I2": {"material": "R06", "vendor": "V04", "recv_from_day": 190, "recv_to_day": 204},
        "I3": {"product": "F01", "start_day": 255, "length_days": 21, "factor": 1.7},
        "I4": {"material": "R09", "vendor": "V05", "start_day": 300, "pct": 0.14},
        "I5": {"material": "R13", "plant": "P3", "start_day": 225, "wrong_days": 3},
    },
    # A third dataset, made for the delivery performance feature. It has the five usual
    # problems at other places and times, plus two new ones: I6 a vendor delivers short,
    # I7 a customer's orders are held.
    "validation": {
        "I1": {"vendor": "V09", "start_day": 350, "ramp_days": 21, "extra_days": 9},
        "I2": {"material": "R05", "vendor": "V03", "recv_from_day": 215, "recv_to_day": 229},
        "I3": {"product": "F03", "start_day": 390, "length_days": 21, "factor": 1.7},
        "I4": {"material": "R04", "vendor": "V02", "start_day": 320, "pct": 0.14},
        "I5": {"material": "R16", "plant": "P2", "start_day": 240, "wrong_days": 3},
        "I6": {"vendor": "V05", "from_day": 200, "to_day": 245, "share": 0.80},
        "I7": {"customer": "C012", "from_day": 280, "to_day": 305, "release_day": 320},
    },
}


def explode_bom(material_id: str, quantity: float = 1.0) -> dict:
    """Break a product down to RAW materials only.

    Example: explode_bom("F01") -> {"R02": 0.6, "R03": 2, "R01": 1, ...}
    It walks down the bill of materials until it reaches raw materials.
    """
    raw_needs = {}  # the answer: raw material id -> quantity needed
    if material_id in RAW_MATERIALS:  # a raw material needs nothing below it
        return {material_id: quantity}
    # find the parts list of this product or sub-assembly
    if material_id in FINISHED_PRODUCTS:
        parts = FINISHED_PRODUCTS[material_id]["parts"]
    else:
        parts = SUB_ASSEMBLIES[material_id][1]
    for part_id, part_qty in parts.items():  # look at every part
        below = explode_bom(part_id, quantity * part_qty)  # go one level down
        for raw_id, raw_qty in below.items():  # add what we found
            raw_needs[raw_id] = raw_needs.get(raw_id, 0) + raw_qty
    return raw_needs
