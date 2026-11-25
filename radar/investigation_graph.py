# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/investigation_graph.py - find the likely CAUSE of an alert with a small LangGraph.

THE PICTURE (Sprint 3, Part 3: StateGraph, nodes, edges)

                    +--> supplier   --+
        START ----> +--> production --+--> supervisor --+--> report
                    +--> stock      --+                 +--> human_review
              (run in PARALLEL)          (waits for all 3)   (conditional edge)

THE LANGGRAPH PARTS USED (all from Sprint 3, Part 3)
    State          a TypedDict: the shared notebook every node reads and writes.
    Reducer        findings is Annotated[list, operator.add]. Three nodes write to it
                   AT THE SAME TIME; without a reducer the last writer would erase
                   the others (the course: "why the default overwrite breaks lists
                   and parallel branches"). operator.add APPENDS instead.
    Nodes          plain Python functions: they receive the state, return an update.
    Edges          START goes to all three specialists: parallel branches.
    Fan-in         add_edge([a, b, c], "supervisor") waits until ALL three finish.
    Conditional    after the supervisor, route() picks "report" (confident) or
    edge           "human_review" (not sure): the AI team asks a person.

WHY A GRAPH AND NOT ONE AGENT? (Sprint 3, Part 5: "compare a parallel design with a
single agent on quality, cost and time")
    The three specialists do not depend on each other, so they can run together.
    These specialists are CODE (free, instant, identical every time). The LLM agent
    later calls this graph as ONE tool and explains the result in words.

THE CAUSES IT CAN NAME
    vendor_slowdown      a vendor delivers later than before
    price_increase       a vendor charges more than before
    bad_batch            a delivered batch has defects that raise scrap
    demand_surge         the material is used much faster than usual
    master_data_error    the planned lead time in master data is far too short

TELLING A SLOWDOWN FROM A MASTER DATA ERROR (changed 2026-11-25; the two look alike today, they differ in HISTORY)
    master data error    the plan was far below reality from the START of the data
    vendor slowdown      the plan matched reality at first, then the vendor became slower (and may still be slow months later)
So both specialists compare the PRESENT with how things were at the START, not with the last few weeks. See docs/README_full.md section 12m.
"""

import operator  # operator.add: the reducer that appends lists
from typing import Annotated, TypedDict  # to describe the state

import pandas as pd  # tables
from langgraph.graph import END, START, StateGraph  # the graph building blocks

CONFIDENT = 0.5  # the supervisor reports on its own only above this confidence


class InvestigationState(TypedDict):
    """The shared notebook of the graph."""

    alert: dict  # the alert to investigate (input)
    findings: Annotated[list, operator.add]  # each specialist ADDS findings here (reducer)
    ranking: list  # the supervisor's ranked causes
    verdict: str  # "report" or "human_review"
    summary: str  # one plain sentence


# ---------------------------------------------------------------------------
# Small helpers that look things up in the tables
# ---------------------------------------------------------------------------
def _vendor_of(t: dict, material: str):
    """Which vendor sells this raw material (from the info records)?"""
    rows = t["info_records"][t["info_records"]["material_id"] == material]  # the info record
    return rows["vendor_id"].iloc[0] if len(rows) else None


def _context(t: dict, alert: dict) -> dict:
    """Work out material, plant, vendor and product for ANY kind of alert."""
    evidence = alert["evidence"]  # the numbers behind the alert
    material = evidence.get("material_id")  # most alerts name a material
    plant = evidence.get("plant_id")  # some name a plant
    vendor = evidence.get("vendor_id")  # some name a vendor
    product = evidence.get("product_id")  # a scrap alert names a product
    if material and not vendor:
        vendor = _vendor_of(t, material)  # look the vendor up
    return {"material": material, "plant": plant, "vendor": vendor, "product": product}


def _finding(specialist: str, cause: str, confidence: float, detail: str) -> dict:
    """One finding: who found it, what cause, how sure (0 to 1), and the plain proof."""
    # float(...): pandas gives numpy numbers, and numpy numbers cannot be saved by the checkpointer
    return {
        "specialist": specialist,
        "cause": cause,
        "confidence": round(float(max(0.0, min(1.0, confidence))), 2),
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# The graph builder. The nodes are defined INSIDE it so they can see the tables.
# ---------------------------------------------------------------------------
def build_investigation_graph(t: dict):
    """Build and compile the graph for one set of (prepared) tables."""

    def supplier_node(state: InvestigationState) -> dict:
        """Specialist 1: is the VENDOR slower or more expensive than before?"""
        alert = state["alert"]
        as_of = pd.Timestamp(alert["first_detected"])  # look only at what was known that day
        ctx = _context(t, alert)
        findings = []  # what this specialist concludes
        if not (ctx["vendor"] and ctx["material"]):
            return {"findings": findings}  # nothing to check without a vendor and material
        po = t["purchase_orders"]
        mine = po[(po["vendor_id"] == ctx["vendor"]) & (po["material_id"] == ctx["material"])]
        # --- lead time: last 28 days against the 122 days before
        got = mine[mine["gr_posting_date"].notna() & (mine["gr_posting_date"] <= as_of)]
        recent = got[got["goods_receipt_date"] > as_of - pd.Timedelta(days=28)]["lead_time_days"]
        base = got[
            (got["goods_receipt_date"] <= as_of - pd.Timedelta(days=28))
            & (got["goods_receipt_date"] > as_of - pd.Timedelta(days=150))
        ]["lead_time_days"]
        # HOW THIS VENDOR USED TO DELIVER: its earliest receipts of this material. A vendor that slowed down months ago is still much slower
        # than it used to be, even though the last four months show no further CHANGE (the old window of 28 against 122 days saw nothing).
        earliest = got.sort_values("goods_receipt_date").head(8)
        if len(earliest) >= 4 and earliest["goods_receipt_date"].max() <= as_of - pd.Timedelta(
            days=28
        ):
            base = earliest["lead_time_days"]
        # A SLOW VENDOR DELIVERS FEWER ORDERS, so the received orders alone hide the slowdown exactly when it is real. An order that is still
        # open and more than 3 days past its promised date (the rule the Purchasing desk uses) has taken AT LEAST as long as it has waited.
        still_open = mine[
            (mine["order_date"] <= as_of)
            & (mine["gr_posting_date"].isna() | (mine["gr_posting_date"] > as_of))
            & (mine["promised_date"] + pd.Timedelta(days=3) < as_of)
        ]
        waiting = (as_of - still_open["order_date"]).dt.days
        recent = pd.concat([recent, waiting.astype(float)])
        if len(recent) >= 2 and len(base) >= 4:
            rise = recent.mean() - base.mean()  # change in average days
            findings.append(
                _finding(
                    "supplier",
                    "vendor_slowdown",
                    rise / 8.0,
                    f"Lead time of {ctx['material']} from {ctx['vendor']}: "
                    f"{base.mean():.1f} -> {recent.mean():.1f} days ({rise:+.1f}).",
                )
            )
        # --- price: the last 2 orders against the median of earlier ones
        known = mine[mine["order_date"] <= as_of].sort_values("order_date")
        earlier = known.iloc[:-2]
        earlier = earlier[earlier["order_date"] > as_of - pd.Timedelta(days=150)]
        if len(known) >= 2 and len(earlier) >= 4:
            change = (
                known.tail(2)["unit_price"].mean() / earlier["unit_price"].median() - 1
            )  # relative change
            findings.append(
                _finding(
                    "supplier",
                    "price_increase",
                    change / 0.14,
                    f"Price of {ctx['material']} from {ctx['vendor']} changed {change:+.0%}.",
                )
            )
        return {"findings": findings}  # the reducer APPENDS these to the shared list

    def production_node(state: InvestigationState) -> dict:
        """Specialist 2: did a BAD BATCH raise the scrap?"""
        alert = state["alert"]
        as_of = pd.Timestamp(alert["first_detected"])
        findings = []
        batch = alert["evidence"].get("suspect_batch")  # a scrap alert already names a suspect
        if not batch:
            return {"findings": findings}  # only scrap alerts point at a batch
        lots = t["inspection_lots"]
        lot = lots[
            (lots["batch_id"] == batch) & (lots["inspection_date"] <= as_of + pd.Timedelta(days=14))
        ]
        if len(lot):
            defect_rate = (
                lot["defects_found"].iloc[0] / lot["sample_size"].iloc[0]
            )  # defects in the sample
            findings.append(
                _finding(
                    "production",
                    "bad_batch",
                    defect_rate / 0.09,
                    f"Batch {batch} had {defect_rate:.0%} defects at inspection (normal about 1%). "
                    f"Vendor: {lot['vendor_id'].iloc[0]}.",
                )
            )
        return {"findings": findings}

    def stock_node(state: InvestigationState) -> dict:
        """Specialist 3: is the material used much faster than usual, or is the planning data wrong?"""
        alert = state["alert"]
        as_of = pd.Timestamp(alert["first_detected"])
        ctx = _context(t, alert)
        findings = []
        if not ctx["material"]:
            return {"findings": findings}
        # --- demand: use in the last 21 days against the 90 days before
        cons = t["consumption"]
        mine = cons[(cons["material_id"] == ctx["material"]) & (cons["posting_date"] <= as_of)]
        recent_use = (
            mine[mine["posting_date"] > as_of - pd.Timedelta(days=21)]["qty"].sum() / 21
        )  # per day
        base_use = (
            mine[
                (mine["posting_date"] <= as_of - pd.Timedelta(days=21))
                & (mine["posting_date"] > as_of - pd.Timedelta(days=111))
            ]["qty"].sum()
            / 90
        )  # per day
        if base_use > 0:
            ratio = recent_use / base_use  # how many times faster than usual
            findings.append(
                _finding(
                    "stock",
                    "demand_surge",
                    (ratio - 1) / 0.7,
                    f"Use of {ctx['material']}: {ratio:.2f}x the usual daily rate.",
                )
            )
        # --- master data: the planned lead time against the real one
        plant = ctx["plant"]
        planned = t["material_plant"]
        planned = planned[
            (planned["material_id"] == ctx["material"])
            & ((planned["plant_id"] == plant) if plant else True)
        ]
        po = t["purchase_orders"]
        received = po[
            (po["material_id"] == ctx["material"])
            & po["gr_posting_date"].notna()
            & (po["gr_posting_date"] <= as_of)
        ].sort_values("goods_receipt_date")
        # A MASTER DATA ERROR is a gap between the plan and reality that has been there SINCE THE DATA BEGAN. A vendor slowdown opens the same
        # gap LATER, so judging the plan against the latest receipts blamed master data for slowdowns (77 of 113 wrong answers in the first
        # 30 random factories). Judge it against the EARLIEST receipts of this material instead; with too little history, use the latest.
        real = received.tail(10)["lead_time_days"]
        earliest = received.head(6)
        if len(earliest) >= 3 and earliest["goods_receipt_date"].max() <= as_of - pd.Timedelta(
            days=28
        ):
            real = earliest["lead_time_days"]
        if len(planned) and len(real) >= 3:
            planned_days = float(planned["planned_lead_time_days"].iloc[0])  # what master data says
            real_days = float(real.median())  # what really happens
            share = planned_days / real_days  # planned as a share of real
            findings.append(
                _finding(
                    "stock",
                    "master_data_error",
                    (1 - share) / 0.6 if share < 0.8 else 0.0,
                    f"Master data says {planned_days:.0f} days, real median is {real_days:.0f} days.",
                )
            )
        return {"findings": findings}

    def supervisor_node(state: InvestigationState) -> dict:
        """The supervisor: rank every finding and write one sentence."""
        ranking = sorted(
            state["findings"], key=lambda f: f["confidence"], reverse=True
        )  # most sure first
        if ranking and ranking[0]["confidence"] >= CONFIDENT:
            top = ranking[0]
            verdict = "report"
            summary = f"Most likely cause: {top['cause']} (confidence {top['confidence']:.2f}). {top['detail']}"
        else:
            verdict = "human_review"
            summary = "No cause is clear enough. A person should look at this alert."
        return {"ranking": ranking, "verdict": verdict, "summary": summary}

    def route(state: InvestigationState) -> str:
        """The conditional edge: which node comes next?"""
        return state["verdict"]  # "report" or "human_review"

    def report_node(state: InvestigationState) -> dict:
        return {}  # nothing to add: the summary is already written

    def human_review_node(state: InvestigationState) -> dict:
        return {"summary": state["summary"] + " (flagged for human review)"}

    builder = StateGraph(InvestigationState)  # the graph is built around the state
    builder.add_node("supplier", supplier_node)  # add the nodes
    builder.add_node("production", production_node)
    builder.add_node("stock", stock_node)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("report", report_node)
    builder.add_node("human_review", human_review_node)
    builder.add_edge(START, "supplier")  # three edges out of START = three parallel branches
    builder.add_edge(START, "production")
    builder.add_edge(START, "stock")
    builder.add_edge(
        ["supplier", "production", "stock"], "supervisor"
    )  # fan-in: wait for all three
    builder.add_conditional_edges(
        "supervisor", route, {"report": "report", "human_review": "human_review"}
    )
    builder.add_edge("report", END)
    builder.add_edge("human_review", END)
    # checkpointer=False: this graph runs INSIDE an agent tool. Without it, the graph would INHERIT the agent's
    # checkpointer and try to save its own state there (this caused the numpy.float64 error in the app).
    return builder.compile(checkpointer=False)  # ready to run


def investigate(graph, alert: dict) -> dict:
    """Run the graph for one alert (a dictionary) and return the final state."""
    return graph.invoke(
        {"alert": alert, "findings": [], "ranking": [], "verdict": "", "summary": ""}
    )


# What the true cause is, for each kind of planted incident (used by the evaluation).
CAUSE_OF_INCIDENT = {
    "SUPPLIER_LEADTIME_DRIFT": "vendor_slowdown",
    "SCRAP_SPIKE": "bad_batch",
    "DEMAND_SURGE": "demand_surge",
    "PRICE_JUMP": "price_increase",
    "MASTER_DATA_LEADTIME": "master_data_error",
}
