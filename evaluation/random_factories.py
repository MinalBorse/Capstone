# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/random_factories.py - a random incident plan for a made-up factory, from a seed.

The three real factories (dev, heldout, validation) have hand-picked incidents. Here the same five incidents are planted at
RANDOM vendors, materials, products and dates, so the radar can be tested on many factories nobody tuned it on.

THE RULES A PLAN MUST FOLLOW (they are the rules the three hand-made plans already follow)
    * every raw material has ONE vendor, so a bad batch (I2) and a price jump (I4) use that material's own vendor
    * the bad batch (I2) is of a material that is the key raw material of some product (that is how scrap shows)
    * the wrong master data (I5) is a (plant, material) pair that really exists, and not of a vendor in another incident
    * I1, I2 and I4 use three DIFFERENT vendors, and I2, I4 and I5 three DIFFERENT materials, so one alert cannot be
      explained by two incidents at once
    * the start days are at least 15 days apart, and every incident starts after the history the rules need (day 150)
      and ends before the data does (day 456)
The same seed always gives the same plan.
"""

import random

from datasets.ebike import catalog as cat

MIN_GAP_DAYS = 15  # between the start days of any two incidents
ATTEMPTS = 500  # tries before giving up on a seed (a plan is nearly always found at once)


def valid_combos() -> list[tuple[str, str]]:
    """The (plant, raw material) pairs that really exist in the factory (the same rule as the generator)."""
    return sorted(
        {
            (p["plant"], raw)
            for f, p in cat.FINISHED_PRODUCTS.items()
            for raw in cat.explode_bom(f)
        }
    )


def random_plan(seed: int) -> dict:
    """A plan for the five incidents: {"I1": {...}, ..., "I5": {...}}, valid by the rules above."""
    rng = random.Random(seed)
    vendors = [v[0] for v in cat.VENDORS]
    key_raws = sorted({p["key_raw"] for p in cat.FINISHED_PRODUCTS.values()})
    combos = valid_combos()
    for _ in range(ATTEMPTS):
        i2_material = rng.choice(key_raws)
        i2_vendor = cat.RAW_MATERIALS[i2_material][2]
        i4_material = rng.choice([m for m in cat.RAW_MATERIALS if m != i2_material])
        i4_vendor = cat.RAW_MATERIALS[i4_material][2]
        i1_vendor = rng.choice(vendors)
        if len({i1_vendor, i2_vendor, i4_vendor}) < 3:
            continue  # three different vendors
        used_vendors = {i1_vendor, i2_vendor, i4_vendor}
        i5_choices = [
            (plant, material)
            for plant, material in combos
            if material not in (i2_material, i4_material)
            and cat.RAW_MATERIALS[material][2] not in used_vendors
        ]
        if not i5_choices:
            continue
        i5_plant, i5_material = rng.choice(i5_choices)
        plan = {
            "I1": {
                "vendor": i1_vendor,
                "start_day": rng.randint(150, 330),
                "ramp_days": 21,
                "extra_days": rng.randint(7, 11),
            },
            "I2": {"material": i2_material, "vendor": i2_vendor},
            "I3": {
                "product": rng.choice(sorted(cat.FINISHED_PRODUCTS)),
                "start_day": rng.randint(250, 400),
                "length_days": 21,
                "factor": round(rng.uniform(1.6, 1.9), 2),
            },
            "I4": {
                "material": i4_material,
                "vendor": i4_vendor,
                "start_day": rng.randint(290, 390),
                "pct": round(rng.uniform(0.10, 0.18), 2),
            },
            "I5": {
                "material": i5_material,
                "plant": i5_plant,
                "start_day": rng.randint(225, 330),
                "wrong_days": 3,
            },
        }
        start = rng.randint(190, 340)
        plan["I2"]["recv_from_day"], plan["I2"]["recv_to_day"] = start, start + 14
        starts = sorted(
            [
                plan["I1"]["start_day"],
                start,
                plan["I3"]["start_day"],
                plan["I4"]["start_day"],
                plan["I5"]["start_day"],
            ]
        )
        if min(b - a for a, b in zip(starts, starts[1:], strict=False)) < MIN_GAP_DAYS:
            continue
        return plan
    raise RuntimeError(f"No valid plan found for seed {seed}.")


def describe(plan: dict) -> str:
    """One short line that names where each incident was planted (for the report)."""
    return (
        f"I1 {plan['I1']['vendor']} d{plan['I1']['start_day']}, I2 {plan['I2']['material']}/{plan['I2']['vendor']} d{plan['I2']['recv_from_day']}, "
        f"I3 {plan['I3']['product']} d{plan['I3']['start_day']} x{plan['I3']['factor']}, I4 {plan['I4']['material']}/{plan['I4']['vendor']} d{plan['I4']['start_day']} +{plan['I4']['pct']:.0%}, "
        f"I5 {plan['I5']['plant']}/{plan['I5']['material']} d{plan['I5']['start_day']}"
    )
