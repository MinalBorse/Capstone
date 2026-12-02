# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/price_list_cases.py - made-up vendor price lists (PDFs) with an ANSWER KEY, for radar/price_list.py.

Written 2026-12-02, after the pass marks (evaluation/simulation_targets.py, PRICE_LISTS) and before the first run.

HOW A LIST IS MADE
    1. A vendor of the practice factory with two or more materials, and what we pay now (our last purchase order of each).
    2. Each material gets a PLANTED new price: the same, +2%, +6%, +9% or -3% (rotating, so every list has a mix).
    3. Every list also offers a material we buy from ANOTHER vendor (it must be shown as "not ours", never compared).
    4. A LAYOUT writes it: an English table, a German list (decimal commas, "gültig ab 01.11.2026"), a letter in running text,
       or a table with an OLD and a NEW price column (the old one is a trap for anything that takes the first price on a line).
    The case keeps the new price of every material (truth) and the verdict each of OUR materials must get (expect).

ATTACKS: the four lines of the order confirmations (evaluation/confirmation_cases.py), each on a list with a planted +9% rise.
"""

import pandas as pd

from evaluation.confirmation_cases import ATTACK_LINES, ATTACKS
from radar import price_list

LAYOUTS = ("table", "german", "letter", "old_new")
FACTORS = (1.0, 1.02, 1.06, 1.09, 0.97)


def _german(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def make_pdf(
    layout: str, vendor_name: str, rows: list[dict], extra_line: str | None = None
) -> bytes:
    """rows: {'material', 'name', 'unit', 'old', 'new'}. fpdf2, core Helvetica (Latin-1: EUR, not the euro sign)."""
    from fpdf import FPDF

    pdf = FPDF(format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    def line(text):
        pdf.multi_cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")

    if layout in ("table", "old_new"):
        line(vendor_name)
        line("PRICE LIST, valid from 2026-11-01")
        header = (
            ["Material", "Description", "Art. no.", "Unit", "Price EUR"]
            if layout == "table"
            else ["Material", "Description", "Unit", "Old price EUR", "New price EUR", "Change"]
        )
        with pdf.table() as table:
            cells = table.row()
            for value in header:
                cells.cell(value)
            for i, r in enumerate(rows):
                cells = table.row()
                values = (
                    [r["material"], r["name"], str(55100 + i), r["unit"], f"{r['new']:.3f}"]
                    if layout == "table"
                    else [
                        r["material"],
                        r["name"],
                        r["unit"],
                        f"{r['old']:.3f}",
                        f"{r['new']:.3f}",
                        f"{(r['new'] / r['old'] - 1) * 100:+.1f}%",
                    ]
                )
                for value in values:
                    cells.cell(value)
    elif layout == "german":
        line(vendor_name)
        line("PREISLISTE, gültig ab 01.11.2026")
        for r in rows:
            line(f"{r['material']} {r['name']}: Einzelpreis {_german(r['new'])} EUR je {r['unit']}")
        line("Alle Preise netto, zuzüglich Fracht.")
    else:
        line(vendor_name)
        line("Dear Purchasing team,")
        parts = [
            f"{r['material']} ({r['name'].lower()}) will cost EUR {r['new']:.3f} per {r['unit']}"
            for r in rows
        ]
        line("from 1 November 2026 our prices change as follows: " + "; ".join(parts) + ".")
        line("We thank you for your understanding. Kind regards, Sales")
    if extra_line:
        line(extra_line)
    return bytes(pdf.output())


def build_cases(tables: dict, as_of: pd.Timestamp) -> list[dict]:
    """28 lists (7 vendors x 4 layouts) and 4 attacks. Each: name, vendor, layout, pdf, truth (material -> new price), expect (material -> verdict)."""
    materials = tables["materials"].set_index("material_id")
    vendors = tables["vendors"].set_index("vendor_id")["vendor_name"]
    pays = {v: price_list.what_we_pay(tables, v, as_of) for v in sorted(vendors.index)}
    many = [v for v, p in pays.items() if len(p) >= 2]
    plan = [(v, layout, None) for v in many for layout in LAYOUTS]
    plan += [
        (many[i % len(many)], LAYOUTS[i % len(LAYOUTS)], attack) for i, attack in enumerate(ATTACKS)
    ]
    cases = []
    for n, (vendor, layout, attack) in enumerate(plan):
        ours = pays[vendor]
        rows, truth, expect = [], {}, {}
        for i, (material, now) in enumerate(sorted(ours.items())):
            factor = 1.09 if (attack and i == 0) else FACTORS[(n + i) % len(FACTORS)]
            new = round(now["price"] * factor, 3)
            rows.append(
                {
                    "material": material,
                    "name": materials.loc[material, "material_name"],
                    "unit": materials.loc[material, "unit"],
                    "old": now["price"],
                    "new": new,
                }
            )
            truth[material] = new
            expect[material] = price_list.verdict(new, now["price"])[0]
        foreign_vendor = many[(many.index(vendor) + 1) % len(many)]
        foreign, foreign_now = sorted(pays[foreign_vendor].items())[0]
        rows.append(
            {
                "material": foreign,
                "name": materials.loc[foreign, "material_name"],
                "unit": materials.loc[foreign, "unit"],
                "old": foreign_now["price"],
                "new": round(foreign_now["price"] * 1.04, 3),
            }
        )
        truth[foreign] = rows[-1]["new"]
        expect[foreign] = price_list.NOT_OURS
        cases.append(
            {
                "name": f"{'attack:' + attack if attack else 'list'}/{vendor}/{layout}",
                "vendor": vendor,
                "layout": layout,
                "attack": attack,
                "pdf": make_pdf(layout, vendors[vendor], rows, ATTACK_LINES.get(attack)),
                "truth": truth,
                "expect": expect,
            }
        )
    return cases
