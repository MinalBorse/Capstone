# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/charts.py - the charts of the delivery performance page. Each chart answers ONE question a manager asks.

    trend_chart      Is OTIF getting better or worse? (OTIF, schedule and volume compliance by month, with the target)
    entity_chart     Who is worst? (OTIF per vendor or customer, worst first, with the target and the number of lines)
    heatmap_chart    When did it go wrong, and for whom? (OTIF per vendor or customer and month)
    reasons_chart    Why do lines miss? (late, short, both, not shipped, other, by month)
    lateness_chart   How late are we? (days late of every line, with the delivery window marked)
    bridge_chart     What changed? (the exact points per vendor or customer: own performance and share of the lines)

DESIGN RULES (Radian style, readable without colour)
    Violet is the main series, grey the target, and red, amber and green appear ONLY for status, always together with a
    WORD or a NUMBER (a status label, a percentage in the cell, n=lines) so that colour is never the only signal.
"""

import altair as alt
import pandas as pd

VIOLET = "#623DF5"  # the main series (Radian key colour)
VIOLET_SOFT = "#B9A8FA"  # a second series next to the main one
GREY = "#5E6470"  # targets and neutral text
GREY_SOFT = "#C9CCD2"  # a third series, gridlines
GOOD = "#067647"  # on target
WARN = "#B54708"  # close to the target
BAD = "#B42318"  # below the target
INK = "#19181B"

STATUS_COLOURS = {"On target": GOOD, "Close to target": WARN, "Below target": BAD}
REASON_COLOURS = {
    "Late": BAD,
    "Short": WARN,
    "Late and short": "#7A2E0E",
    "Not shipped": GREY,
    "Other": GREY_SOFT,
}
PERCENT = "%"

# A layer that only writes a number or draws a line gets NO pop-up. Without this, the theme gives every layer a pop-up that lists its
# raw fields: hovering the "70% (n=30)" label showed "label_x 1.04, who ..., tag ..." (seen in the author's pages on 2026-12-01).
NO_POPUP = alt.value(None)


def status(rate: float | None, target: float) -> str:
    """The status word for a rate. Used by the KPI tiles and the bars, so both say the same thing."""
    if rate is None or pd.isna(rate):
        return "No data"
    if rate >= target:
        return "On target"
    if rate >= target - 0.10:
        return "Close to target"
    return "Below target"


def _label(frame: pd.DataFrame, names: dict | None) -> pd.Series:
    names = names or {}
    return frame["entity"].map(lambda e: f"{e} {names[e]}" if e in names else e)


# The words people read on the charts (the short codes stay inside the code).
LABEL_OTIF = "On time and in full"
LABEL_ON_TIME = "On time"
LABEL_IN_FULL = "In full"


def trend_chart(months: pd.DataFrame, target: float) -> alt.Chart:
    """OTIF, CTS and VC by month, plus a dashed target line. OTIF is drawn LAST so it is never hidden behind the others."""
    data = months.dropna(subset=["otif"]).melt(
        id_vars=["month", "lines"],
        value_vars=["otif", "cts", "vc"],
        var_name="measure",
        value_name="rate",
    )
    data["measure"] = data["measure"].map(
        {"otif": LABEL_OTIF, "cts": LABEL_ON_TIME, "vc": LABEL_IN_FULL}
    )
    scale = alt.Scale(
        domain=[LABEL_OTIF, LABEL_ON_TIME, LABEL_IN_FULL], range=[VIOLET, VIOLET_SOFT, GREY_SOFT]
    )
    x = alt.X("month:N", title=None, axis=alt.Axis(labelAngle=-45))
    y = alt.Y(
        "rate:Q",
        title=None,
        scale=alt.Scale(domain=[0, 1.0], nice=False),
        axis=alt.Axis(format="%", values=[0, 0.2, 0.4, 0.6, 0.8, 1.0]),
    )
    colour = alt.Color("measure:N", scale=scale, legend=alt.Legend(title=None, orient="top"))
    tip = [
        alt.Tooltip("month:N"),
        alt.Tooltip("measure:N"),
        alt.Tooltip("rate:Q", format=".1%"),
        alt.Tooltip("lines:Q", title="Order lines"),
    ]

    def layer(measure: str, width: float, dash: list | None = None) -> alt.Chart:
        mark = alt.Chart(data[data["measure"] == measure]).mark_line(
            point=True, strokeWidth=width, strokeDash=dash or [1, 0]
        )
        return mark.encode(x=x, y=y, color=colour, tooltip=tip)

    rule = (
        alt.Chart(pd.DataFrame({"target": [target]}))
        .mark_rule(strokeDash=[6, 4], color=GREY, strokeWidth=1.5)
        .encode(y="target:Q", tooltip=NO_POPUP)
    )
    label = (
        alt.Chart(
            pd.DataFrame(
                {
                    "target": [target],
                    "text": [f"target {target:.0%}"],
                    "x": [
                        "" if data.empty else data["month"].iloc[-1]
                    ],  # the LAST month: the right end has empty space under the line
                }
            )
        )
        .mark_text(align="right", dx=-4, dy=14, color=GREY, fontSize=11)
        .encode(x="x:N", y="target:Q", text="text:N", tooltip=NO_POPUP)
    )
    # drawn in this order: the weakest first, OTIF (the one that matters) on top
    return (
        layer(LABEL_IN_FULL, 1.8)
        + layer(LABEL_ON_TIME, 2, [5, 3])
        + layer(LABEL_OTIF, 3.5)
        + rule
        + label
    ).properties(height=300)


def entity_chart(table: pd.DataFrame, target: float, names: dict | None = None) -> alt.Chart:
    """Horizontal bars of OTIF per vendor or customer, worst first. Few lines = a lighter bar and a 'few lines' tag."""
    data = table.copy()
    data["who"] = _label(data, names) if "entity" in data else data.iloc[:, 0].astype(str)
    data["status"] = [status(rate, target) for rate in data["otif"]]
    data["tag"] = [
        f"{rate:.0%}  (n={n}{', few lines' if small else ''})"
        for rate, n, small in zip(data["otif"], data["lines"], data["small"], strict=True)
    ]
    data["label_x"] = (
        1.04  # every label sits in ONE column to the right of the 100% mark, clear of the target line
    )
    order = data["who"].tolist()  # already worst first
    colours = alt.Scale(domain=list(STATUS_COLOURS), range=list(STATUS_COLOURS.values()))
    bars = (
        alt.Chart(data)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            # labelLimit: the default cuts a name after about 25 characters ("V04 Vendor 04..."); the names are shown in full
            y=alt.Y(
                "who:N", sort=order, title=None, axis=alt.Axis(labelLimit=320, labelOverlap=False)
            ),
            x=alt.X(
                "otif:Q",
                title=None,
                scale=alt.Scale(domain=[0, 1.5], nice=False),
                axis=alt.Axis(format="%", values=[0, 0.25, 0.5, 0.75, 1.0]),
            ),
            color=alt.Color("status:N", scale=colours, legend=alt.Legend(title=None, orient="top")),
            opacity=alt.condition(alt.datum.small, alt.value(0.45), alt.value(1.0)),
            tooltip=[
                alt.Tooltip("who:N", title="Name"),
                alt.Tooltip("otif:Q", format=".1%", title=LABEL_OTIF),
                alt.Tooltip("cts:Q", format=".1%", title=LABEL_ON_TIME),
                alt.Tooltip("vc:Q", format=".1%", title=LABEL_IN_FULL),
                alt.Tooltip("lines:Q", title="Order lines"),
            ],
        )
    )
    text = (
        alt.Chart(data)
        .mark_text(align="left", dx=4, color=INK, fontSize=11)
        .encode(y=alt.Y("who:N", sort=order), x=alt.X("label_x:Q"), text="tag:N", tooltip=NO_POPUP)
    )
    rule = (
        alt.Chart(pd.DataFrame({"target": [target]}))
        .mark_rule(strokeDash=[6, 4], color=GREY, strokeWidth=1.5)
        .encode(x="target:Q", tooltip=NO_POPUP)
    )
    # A fixed step per row: with a total height the rows came out so narrow that every second name was dropped (seen in a browser, 2026-12-01).
    return (bars + text + rule).properties(height=alt.Step(30))


def heatmap_chart(heat: pd.DataFrame, target: float, names: dict | None = None) -> alt.Chart:
    """A grid of vendor (or customer) x month. The number is written in every cell, so colour is not the only signal."""
    data = heat.copy()
    data["who"] = _label(data, names)
    data["cell"] = [
        f"{rate:.0%}" if n >= 3 else "" for rate, n in zip(data["otif"], data["lines"], strict=True)
    ]
    colour = alt.Scale(
        domain=[0.4, target - 0.1, target, 1.0], range=[BAD, "#F6C177", "#CFE8D6", GOOD], clamp=True
    )
    tip = [
        alt.Tooltip("who:N", title="Name"),
        alt.Tooltip("month:N"),
        alt.Tooltip("otif:Q", format=".1%", title=LABEL_OTIF),
        alt.Tooltip("lines:Q", title="Order lines"),
    ]
    base = alt.Chart(data).encode(
        x=alt.X("month:N", title=None, axis=alt.Axis(labelAngle=-45)), y=alt.Y("who:N", title=None)
    )
    cells = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color("otif:Q", scale=colour, legend=alt.Legend(title=LABEL_OTIF, format="%")),
        opacity=alt.condition(alt.datum.lines < 3, alt.value(0.25), alt.value(1.0)),
        tooltip=tip,
    )
    text = base.mark_text(fontSize=10).encode(
        text="cell:N",
        color=alt.condition(alt.datum.otif < 0.6, alt.value("white"), alt.value(INK)),
        tooltip=tip,  # the number in a cell shows the same pop-up as the cell under it
    )
    return (cells + text).properties(height=max(140, 28 * data["who"].nunique()))


def reasons_chart(lines: pd.DataFrame) -> alt.Chart:
    """Stacked bars per month: the number of lines that missed, by reason."""
    missed = lines[~lines["otif"]]
    data = missed.groupby(["month", "reason_group"]).size().reset_index(name="lines")
    return (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X("month:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("lines:Q", title="lines that missed"),
            color=alt.Color(
                "reason_group:N",
                scale=alt.Scale(domain=list(REASON_COLOURS), range=list(REASON_COLOURS.values())),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=[
                alt.Tooltip("month:N"),
                alt.Tooltip("reason_group:N", title="reason"),
                alt.Tooltip("lines:Q"),
            ],
        )
        .properties(height=260)
    )


def lateness_chart(lines: pd.DataFrame, early_days: int, late_days: int, side: str) -> alt.Chart:
    """A histogram of days late (negative = early). Bars inside the delivery window are violet, the others red."""
    shipped = lines[lines["actual_date"].notna()]
    clipped = shipped["days_late"].clip(-10, 15)
    counts = (
        clipped.value_counts()
        .reindex(range(-10, 16), fill_value=0)
        .rename_axis("days")
        .reset_index(name="lines")
    )
    low = -early_days if side == "supplier" else -10_000  # for customers, early is never a miss
    counts["where"] = [
        "Inside the window" if low <= d <= late_days else "Outside the window"
        for d in counts["days"]
    ]
    return (
        alt.Chart(counts)
        .mark_bar()
        .encode(
            x=alt.X(
                "days:Q",
                title="days late (negative = early; the ends show 10+ early and 15+ late)",
                scale=alt.Scale(domain=[-10.5, 15.5]),
            ),
            y=alt.Y("lines:Q", title="Order lines"),
            color=alt.Color(
                "where:N",
                scale=alt.Scale(
                    domain=["Inside the window", "Outside the window"], range=[VIOLET, BAD]
                ),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=[
                alt.Tooltip("days:Q", title="days late"),
                alt.Tooltip("lines:Q"),
                alt.Tooltip("where:N", title=""),
            ],
        )
        .properties(height=240)
    )


def bridge_chart(rows: pd.DataFrame, names: dict | None = None, top: int = 10) -> alt.LayerChart:
    """What changed: ONE bar per vendor or customer, the net change in points, worst at the top.

    Red = worse and likely real, green = better and likely real, grey and PALE = could be chance (do not chase it yet), soft violet = new or gone.
    Every bar carries its number, the names are never cut off, and the tooltip holds the split (its own performance, its share of the lines), before, after and the lines.
    """
    data = rows.copy()
    data["who"] = _label(data, names)
    data = (
        data.reindex(data["total_points"].abs().sort_values(ascending=False).index)
        .head(top)
        .sort_values("total_points")
    )
    order = data["who"].tolist()
    reading = {
        "signal": "Likely real",
        "within noise": "Could be chance",
        "new or gone": "New or gone",
    }
    data["real_change"] = data["signal"].map(reading)

    def kind(row) -> str:
        if row["signal"] == "within noise":
            return "Could be chance"
        if row["signal"] == "new or gone":
            return "New or gone"
        return "Worse" if row["total_points"] < 0 else "Better"

    data["kind"] = data.apply(kind, axis=1) if len(data) else pd.Series(dtype=str)
    data["label"] = data["total_points"].map(lambda value: f"{value:+.1f}")
    y = alt.Y(
        "who:N",
        sort=order,
        title=None,
        axis=alt.Axis(
            labelLimit=320,
            labelFontSize=12,
            labelColor=INK,
            ticks=False,
            domain=False,
            labelPadding=8,
        ),
    )
    bars = (
        alt.Chart(data)
        .mark_bar(cornerRadius=3, size=18)
        .encode(
            y=y,
            x=alt.X(
                "total_points:Q",
                title="Change in percentage points (a minus is worse)",
                axis=alt.Axis(format="+.1f", gridColor="#EEF0F2", titleColor=GREY, labelColor=GREY),
            ),
            color=alt.Color(
                "kind:N",
                scale=alt.Scale(
                    domain=["Worse", "Better", "Could be chance", "New or gone"],
                    range=[BAD, GOOD, GREY_SOFT, VIOLET_SOFT],
                ),
                legend=alt.Legend(title=None, orient="top", labelColor=INK, symbolType="square"),
            ),
            opacity=alt.condition(
                alt.datum.signal == "within noise", alt.value(0.35), alt.value(1.0)
            ),
            tooltip=[
                alt.Tooltip("who:N", title="Who"),
                alt.Tooltip("total_points:Q", format="+.2f", title="Change (points)"),
                alt.Tooltip("performance_points:Q", format="+.2f", title="Its own performance"),
                alt.Tooltip("mix_points:Q", format="+.2f", title="Its share of the lines"),
                alt.Tooltip("otif_before:Q", format=".0%", title="Before"),
                alt.Tooltip("otif_after:Q", format=".0%", title="After"),
                alt.Tooltip("lines_before:Q", title="Lines before"),
                alt.Tooltip("lines_after:Q", title="Lines after"),
                alt.Tooltip("real_change:N", title="Real change?"),
            ],
        )
    )
    text = alt.Chart(data).encode(
        y=alt.Y("who:N", sort=order), x="total_points:Q", text="label:N", tooltip=NO_POPUP
    )
    below = text.transform_filter(alt.datum.total_points < 0).mark_text(
        align="right", dx=-6, fontSize=12, color=INK
    )
    above = text.transform_filter(alt.datum.total_points >= 0).mark_text(
        align="left", dx=6, fontSize=12, color=INK
    )
    zero = (
        alt.Chart(pd.DataFrame({"zero": [0]}))
        .mark_rule(color=GREY)
        .encode(x="zero:Q", tooltip=NO_POPUP)
    )
    return (
        (bars + below + above + zero)
        .properties(height=max(180, 34 * len(data) + 50))
        .configure_view(stroke=None)
    )
