"""
views/overview.py - a monthly briefing: key numbers and charts. NO AI on this page.

Why have a page without AI?
    Simple, fixed questions ("what was revenue last month?") do not need an
    agent. Plain SQL is faster, free and gives the same answer every time.
    Knowing when NOT to use an agent is part of good agent design.

THE CONCEPTS USED HERE
    Agent vs pipeline    -> this page is a PIPELINE: fixed steps, always the same
                            (the Ask page is the AGENT)                  (Sprint 3, Part 1)
    Shared, tested maths -> it uses analytics.py, the same code as the
                            agent's compare_segments tool
    Caching              -> @st.cache_data(ttl=300): the same queries are not
                            re-run on every click, for 5 minutes

HOW THE PAGE READS (top to bottom, like an analyst's briefing)
    1. The briefing  -> what changed, in plain sentences built from the numbers
    2. Key numbers   -> 4 tiles, each with a 6-month trend line
    3. Why           -> the margin bridge and the discounts vs the 10% policy
    4. Where         -> revenue by product, margin by category
    5. Details       -> the territory table and the tables in the database

ONE MEANING PER COLOUR, on every chart
    cobalt = this month · slate = the month before · red = a drop or a breach
    teal = a rise · amber = the discount policy limit

A GOOD TEST (2026-11-04)
    With the Wi-Fi off, this page still works, while the Ask page cannot reach
    the AI: the pipeline needs no AI.
"""

import html

import altair as alt
import pandas as pd
import streamlit as st

from app import analytics
from app.database import DatabaseMissingError, database_exists
from app.ui.components import page_header

# The page's palette: one meaning per colour (see the note at the top).
INK = "#16202B"
COBALT = "#1F4FD1"
SLATE = "#8A94A6"
RED = "#C8423B"
TEAL = "#0F766E"
AMBER = "#B45309"
GRID = "#E7EBF0"
FONT = "IBM Plex Sans, Helvetica Neue, Arial, sans-serif"
POLICY_LIMIT = 10  # discounts above 10% need the sales director's approval

page_header(
    "Data overview",
    "Last month's key numbers and what drove them, calculated directly from the database. "
    "No AI is used on this page.",
    eyebrow="Analyse",
)

# Stop early with a clear message if there is no data yet.
if not database_exists():
    st.error(
        "The database was not found. Create it with: uv run python data/seed_mini.py",
        icon=":material/error:",
    )
    st.stop()  # nothing below this line runs


# ---------------------------------------------------------------------------
# Cached data loading
# ---------------------------------------------------------------------------
# @st.cache_data remembers the result for 5 minutes (ttl = time to live),
# so clicking around the app does not re-run the same queries every time.
@st.cache_data(ttl=300)
def load_monthly():
    return analytics.monthly_kpis()


@st.cache_data(ttl=300)
def load_comparison(dimension: str):
    """Last month vs the month before, per segment (the same tested maths as the agent)."""
    return analytics.compare_segments(dimension)


@st.cache_data(ttl=300)
def load_tables():
    return analytics.table_overview()


try:
    monthly = load_monthly()
    territory = load_comparison("territory")
    products = pd.DataFrame(load_comparison("product").rows)
    categories = pd.DataFrame(load_comparison("category").rows)
    tables = load_tables()
except DatabaseMissingError as error:
    st.error(str(error))
    st.stop()

total = territory.total
last_label = territory.periods.last_label
previous_label = territory.periods.previous_label
territories = pd.DataFrame(territory.rows)
bridge = pd.DataFrame(analytics.margin_bridge(territory))
complete = monthly.iloc[:-1]  # the last row is the current month, still in progress


def style(chart: alt.Chart, height: int) -> alt.Chart:
    """The same quiet look for every chart: the app's font, light grid, no frame."""
    return (
        chart.properties(height=height)
        .configure(font=FONT)
        .configure_view(stroke=None)
        .configure_axis(
            labelColor="#5B6575",
            titleColor="#5B6575",
            gridColor=GRID,
            domainColor=GRID,
            tickColor=GRID,
            labelFontSize=12,
            titleFontSize=12,
            titleFontWeight="normal",
        )
        .configure_legend(labelColor="#5B6575", labelFontSize=12, orient="bottom", title=None)
        .configure_text(font=FONT)
        .configure_title(font=FONT)
    )


# ---------------------------------------------------------------------------
# 1. The briefing: what changed, in plain sentences (built from the numbers)
# ---------------------------------------------------------------------------
worst = bridge.iloc[0]  # the segment with the biggest negative effect
worst_row = territories.set_index("segment").loc[worst["segment"]]
margin_change = total["margin_change_pts"]
revenue_pct = (total["last_revenue"] - total["prev_revenue"]) / (total["prev_revenue"] or 1) * 100
revenue_words = (
    f"about the same as {previous_label[:-5]}"  # "September 2026" -> "September"
    if abs(revenue_pct) < 0.5
    else f"{revenue_pct:+.1f}% on {previous_label[:-5]}"
)
direction = "fell" if margin_change < 0 else "rose"

sentences = [
    f"In {last_label}, gross margin {direction} {abs(margin_change):.2f} points to "
    f"{total['last_margin_pct']:.2f}%, on revenue of {total['last_revenue']:,.0f} "
    f"({revenue_words})."
]
if margin_change < 0 and worst["effect_pts"] < 0:
    sentences.append(
        f"{worst['segment']} explains {abs(worst['effect_pts']):.2f} points of the change: "
        f"its own margin fell from {worst_row['prev_margin_pct']:.2f}% to "
        f"{worst_row['last_margin_pct']:.2f}%."
    )
    if worst_row["last_discount_pct"] > POLICY_LIMIT:
        sentences.append(
            f"Its discount rate rose to {worst_row['last_discount_pct']:.2f}%, above the "
            f"{POLICY_LIMIT}% limit that needs the sales director's approval."
        )
sentences.append("Ask the AI on the Ask page why, and it will show its evidence.")

st.markdown(
    f"""
    <div style="border-left: 4px solid {COBALT}; background: #FFFFFF; border-radius: 0 10px 10px 0;
                padding: 1rem 1.25rem; margin: 0.25rem 0 1.25rem 0; max-width: 76ch;">
      <div style="font-weight: 600; color: {INK}; margin-bottom: 0.35rem;">
        {html.escape(last_label)} at a glance
      </div>
      <div style="color: {INK}; font-size: 1.02rem; line-height: 1.65;">
        {html.escape(" ".join(sentences))}
      </div>
    </div>
    """,
    unsafe_allow_html=True,  # safe: every value above went through html.escape()
)


# ---------------------------------------------------------------------------
# 2. Key numbers: 4 tiles, each with the trend of the last complete months
# ---------------------------------------------------------------------------
st.subheader(f"Key numbers, {last_label} compared with {previous_label}")
aov = complete["avg_order_value"].tolist()


def pct_change(new: float, old: float) -> tuple[str, str]:
    """The change in %, and its colour: grey when it is too small to matter (under 0.5%)."""
    change = (new - old) / old * 100 if old else 0.0
    change = 0.0 if abs(change) < 0.05 else change  # never show "-0.0%"
    return f"{change:+.1f}% vs {previous_label[:3]}", "off" if abs(change) < 0.5 else "normal"


revenue_delta, revenue_colour = pct_change(total["last_revenue"], total["prev_revenue"])
aov_delta, aov_colour = pct_change(aov[-1], aov[-2])
tiles = st.columns(4)
with tiles[0]:
    st.metric(
        "Revenue",
        f"{total['last_revenue']:,.0f}",
        delta=revenue_delta,
        delta_color=revenue_colour,
        chart_data=complete["revenue"].tolist(),
        chart_type="area",
        border=True,
    )
with tiles[1]:
    st.metric(
        "Gross margin",
        f"{total['last_margin_pct']:.2f}%",
        delta=f"{total['margin_change_pts']:+.2f} pts vs {previous_label[:3]}",
        chart_data=complete["gross_margin_pct"].tolist(),
        border=True,
    )
with tiles[2]:
    # More discount is BAD, so "inverse" shows an increase in red.
    st.metric(
        "Discount rate",
        f"{total['last_discount_pct']:.2f}%",
        delta=f"{total['discount_change_pts']:+.2f} pts vs {previous_label[:3]}",
        delta_color="inverse",
        chart_data=complete["discount_rate_pct"].tolist(),
        border=True,
    )
with tiles[3]:
    st.metric(
        "Average order value",
        f"{aov[-1]:,.0f}",
        delta=aov_delta,
        delta_color=aov_colour,
        chart_data=aov,
        border=True,
    )
st.caption(
    f"The small lines show {len(complete)} complete months. "
    "The current month is left out until it ends."
)


# ---------------------------------------------------------------------------
# 3. Why did margin change? The margin bridge and the discount policy
# ---------------------------------------------------------------------------
st.subheader("What drove the margin change")
# The margin bridge: full width, so every label has room.
st.markdown(f"**Margin bridge, {previous_label} to {last_label}**")
st.caption("Each bar is how many points a territory added or took away.")
# Build the waterfall: start, one step per effect, end.
rows = [
    {
        "label": previous_label[:3],
        "start": 0.0,
        "end": total["prev_margin_pct"],
        "kind": "total",
    }
]
level = total["prev_margin_pct"]
for effect in bridge.itertuples():
    rows.append(
        {
            "label": effect.segment,
            "start": level,
            "end": level + effect.effect_pts,
            "kind": "drop" if effect.effect_pts < 0 else "rise",
            "effect": effect.effect_pts,
        }
    )
    level += effect.effect_pts
rows.append(
    {"label": last_label[:3], "start": 0.0, "end": total["last_margin_pct"], "kind": "total"}
)
water = pd.DataFrame(rows)
low = min(water.loc[water["kind"] != "total", ["start", "end"]].min()) - 0.4
high = max(water[["start", "end"]].max()) + 0.3
water["start"] = water["start"].clip(lower=low)  # the two total bars start at the axis
water["text"] = [
    f"{r.end:.2f}%" if r.kind == "total" else f"{r.effect:+.2f}" for r in water.itertuples()
]
order = water["label"].tolist()
x = alt.X("label:N", sort=order, title=None, axis=alt.Axis(labelAngle=0, labelLimit=110))
colour = alt.Color(
    "kind:N",
    scale=alt.Scale(domain=["total", "drop", "rise"], range=[INK, RED, TEAL]),
    legend=None,
)
bars = (
    alt.Chart(water)
    .mark_bar(size=46, cornerRadius=2)
    .encode(
        x=x,
        y=alt.Y(
            "start:Q",
            scale=alt.Scale(domain=[low, high], nice=False),
            title="Gross margin %",
            axis=alt.Axis(format=".1f"),
        ),
        y2="end:Q",
        color=colour,
        tooltip=[
            alt.Tooltip("label:N", title="Step"),
            alt.Tooltip("text:N", title="Value"),
        ],
    )
)
water["top"] = water[["start", "end"]].max(axis=1)  # labels sit on top of each bar
labels = (
    alt.Chart(water)
    .mark_text(dy=-8, fontSize=12, fontWeight=600)
    .encode(x=x, y=alt.Y("top:Q"), text="text:N", color=colour)
)
st.altair_chart(style(bars + labels, 290), width="stretch", theme=None)


# The discount chart: its own row.
st.markdown("**Discount rate vs the 10% policy**")
st.caption(f"Grey dot: {previous_label}. Coloured dot: {last_label}.")
dumb = territories[["segment", "prev_discount_pct", "last_discount_pct"]].copy()
dumb["breach"] = dumb["last_discount_pct"] > POLICY_LIMIT
dumb["label_x"] = dumb[["prev_discount_pct", "last_discount_pct"]].max(axis=1)
dumb = dumb.sort_values("last_discount_pct", ascending=False)
order_t = dumb["segment"].tolist()
xmax = max(dumb["last_discount_pct"].max(), POLICY_LIMIT) + 2.5
y = alt.Y("segment:N", sort=order_t, title=None)
xs = alt.Scale(domain=[0, xmax], nice=False)
zone = (
    alt.Chart(pd.DataFrame({"a": [POLICY_LIMIT], "b": [xmax]}))
    .mark_rect(color=AMBER, opacity=0.08)
    .encode(x=alt.X("a:Q", scale=xs), x2="b:Q")
)
limit = (
    alt.Chart(pd.DataFrame({"x": [POLICY_LIMIT]}))
    .mark_rule(color=AMBER, strokeDash=[4, 3], strokeWidth=1.5)
    .encode(x=alt.X("x:Q", scale=xs))
)
limit_text = (
    alt.Chart(pd.DataFrame({"x": [POLICY_LIMIT], "t": ["needs approval"]}))
    .mark_text(color=AMBER, align="left", dx=5, dy=-6, fontSize=11, baseline="bottom")
    .encode(x=alt.X("x:Q", scale=xs), y=alt.value(0), text="t:N")
)
lines = (
    alt.Chart(dumb)
    .mark_rule(color="#C9D0DA", strokeWidth=2)
    .encode(
        y=y,
        x=alt.X(
            "prev_discount_pct:Q",
            scale=xs,
            title="Discount rate %",
            axis=alt.Axis(format=".0f"),
        ),
        x2="last_discount_pct:Q",
    )
)
before = (
    alt.Chart(dumb)
    .mark_circle(size=90, color=SLATE, opacity=1)
    .encode(y=y, x=alt.X("prev_discount_pct:Q", scale=xs))
)
after = (
    alt.Chart(dumb)
    .mark_circle(size=130, opacity=1)
    .encode(
        y=y,
        x=alt.X("last_discount_pct:Q", scale=xs),
        color=alt.condition(alt.datum.breach, alt.value(RED), alt.value(COBALT)),
        tooltip=[
            alt.Tooltip("segment:N", title="Territory"),
            alt.Tooltip("prev_discount_pct:Q", title=previous_label, format=".2f"),
            alt.Tooltip("last_discount_pct:Q", title=last_label, format=".2f"),
        ],
    )
)
after_text = (
    alt.Chart(dumb)
    .mark_text(align="left", dx=11, fontSize=12, fontWeight=600)
    .encode(
        y=y,
        x=alt.X("label_x:Q", scale=xs),
        text=alt.Text("last_discount_pct:Q", format=".1f"),
        color=alt.condition(alt.datum.breach, alt.value(RED), alt.value(INK)),
    )
)
st.altair_chart(
    style(zone + limit + limit_text + lines + before + after + after_text, 230),
    width="stretch",
    theme=None,
)


# ---------------------------------------------------------------------------
# 4. Where does the money come from? Products and categories
# ---------------------------------------------------------------------------
st.subheader(f"Where the money comes from, {last_label}")
left, right = st.columns(2, gap="large")

with left:
    st.markdown("**Revenue by product**")
    st.caption("Bar length is revenue; the label adds the product's margin.")
    prod = products[["segment", "last_revenue", "last_margin_pct"]].copy()
    prod["label"] = [
        f"{r.last_revenue / 1000:,.0f}k · {r.last_margin_pct:.1f}% margin"
        for r in prod.itertuples()
    ]
    ymax = prod["last_revenue"].max() * 1.8  # room for the labels
    y = alt.Y("segment:N", sort="-x", title=None)
    bars = (
        alt.Chart(prod)
        .mark_bar(color=COBALT, cornerRadiusEnd=3, height=22)
        .encode(
            y=y,
            x=alt.X(
                "last_revenue:Q",
                title=None,
                scale=alt.Scale(domain=[0, ymax]),
                axis=alt.Axis(format="~s", grid=False, labels=False, ticks=False, domain=False),
            ),
            tooltip=[
                alt.Tooltip("segment:N", title="Product"),
                alt.Tooltip("last_revenue:Q", title="Revenue", format=",.0f"),
                alt.Tooltip("last_margin_pct:Q", title="Margin %", format=".2f"),
            ],
        )
    )
    text = bars.mark_text(align="left", dx=6, fontSize=12, color=INK).encode(text="label:N")
    st.altair_chart(style(bars + text, 250), width="stretch", theme=None)

with right:
    st.markdown("**Gross margin by category**")
    st.caption(f"The line is the company margin, {total['last_margin_pct']:.2f}%.")
    cat = categories[["segment", "last_margin_pct", "last_revenue"]].copy()
    cat["above"] = cat["last_margin_pct"] >= total["last_margin_pct"]
    xmax = cat["last_margin_pct"].max() * 1.18
    y = alt.Y("segment:N", sort="-x", title=None)
    bars = (
        alt.Chart(cat)
        .mark_bar(cornerRadiusEnd=3, height=22)
        .encode(
            y=y,
            x=alt.X(
                "last_margin_pct:Q",
                title=None,
                scale=alt.Scale(domain=[0, xmax]),
                axis=alt.Axis(grid=False, labels=False, ticks=False, domain=False),
            ),
            color=alt.condition(alt.datum.above, alt.value(TEAL), alt.value(SLATE)),
            tooltip=[
                alt.Tooltip("segment:N", title="Category"),
                alt.Tooltip("last_margin_pct:Q", title="Margin %", format=".2f"),
                alt.Tooltip("last_revenue:Q", title="Revenue", format=",.0f"),
            ],
        )
    )
    text = bars.mark_text(
        align="right", dx=-6, fontSize=12, fontWeight=600, color="#FFFFFF"
    ).encode(
        text=alt.Text("last_margin_pct:Q", format=".1f"),
        color=alt.value("#FFFFFF"),  # white on the bar (the bars' colour rule would hide it)
    )
    company = (
        alt.Chart(pd.DataFrame({"x": [total["last_margin_pct"]]}))
        .mark_rule(color=INK, strokeDash=[3, 3])
        .encode(x=alt.X("x:Q", scale=alt.Scale(domain=[0, xmax])))
    )
    st.altair_chart(style(bars + text + company, 250), width="stretch", theme=None)


# ---------------------------------------------------------------------------
# 5. Details: the territory table and the tables in the database
# ---------------------------------------------------------------------------
with st.expander("Territory details"):
    st.dataframe(
        territory.rows,
        hide_index=True,
        column_order=[
            "segment",
            "last_revenue",
            "prev_margin_pct",
            "last_margin_pct",
            "margin_change_pts",
            "prev_discount_pct",
            "last_discount_pct",
        ],
        column_config={
            "segment": "Territory",
            "last_revenue": st.column_config.NumberColumn(f"Revenue {last_label}", format="%d"),
            "prev_margin_pct": st.column_config.NumberColumn(
                f"Margin {previous_label}", format="%.2f%%"
            ),
            "last_margin_pct": st.column_config.NumberColumn(
                f"Margin {last_label}", format="%.2f%%"
            ),
            "margin_change_pts": st.column_config.NumberColumn(
                "Margin change (pts)", format="%+.2f"
            ),
            "prev_discount_pct": st.column_config.NumberColumn(
                f"Discount {previous_label}", format="%.2f%%"
            ),
            "last_discount_pct": st.column_config.NumberColumn(
                f"Discount {last_label}", format="%.2f%%"
            ),
        },
    )

with st.expander("Tables in the database"):
    st.dataframe(
        tables,
        hide_index=True,
        column_config={
            "table": "Table",
            "rows": st.column_config.NumberColumn("Rows", format="%d"),
        },
    )
