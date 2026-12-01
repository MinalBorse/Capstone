# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/make_diagrams.py - draws the figures of docs/SIMULATION_AND_TESTING_LOG.md into docs/images/. Needs matplotlib (the pictures are already saved,
so you only need this to redraw them).

    uv run python evaluation/make_diagrams.py            (uv add --dev matplotlib  if it is missing)

Every number in a figure comes from the log, the saved results or the build times of the packages; none is made up for the picture.
"""

import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs" / "images"
LOG = ROOT / "docs" / "SIMULATION_AND_TESTING_LOG.md"

LANES = [
    "Findings (placed in the window\nwhere each was made)",
    "Clean-up and AI simulations",
    "Front end (journeys, bots)",
    "Chaos bots and race fixes",
    "Cause finder and run-out",
    "Documents and hygiene",
]
COLOURS = ["#C0392B", "#4C78A8", "#59A14F", "#E15759", "#B07AA1", "#8C8C8C"]
# (UTC time, package, lane). The build times of the packages, read from the files themselves.
PACKAGES = [
    ("2026-11-24 12:20:41", "cleanup", 1), ("2026-11-24 12:49:19", "simulations", 1), ("2026-11-24 13:02:19", "preflight fix", 1), ("2026-11-24 13:28:56", "attacker diagnostics", 1),
    ("2026-11-24 13:39:56", "attacker refusals", 1), ("2026-11-24 13:53:16", "persona fix", 1), ("2026-11-24 14:03:44", "persona amendments", 1),
    ("2026-11-24 14:21:28", "sign-in fix", 2), ("2026-11-24 14:40:07", "browser journeys", 2), ("2026-11-24 14:51:18", "journeys fix", 2), ("2026-11-24 15:17:41", "bot step 1", 2),
    ("2026-11-24 15:55:23", "bot findings", 2), ("2026-11-24 16:12:10", "bot suite", 2), ("2026-11-24 16:45:32", "suite amendment", 2), ("2026-11-24 17:06:28", "engine update", 2),
    ("2026-11-24 18:14:53", "chaos + race fix", 3), ("2026-11-25 08:47:34", "chaos fix 2", 3), ("2026-11-25 09:08:48", "chaos fix 3", 3), ("2026-11-25 09:27:19", "chaos fix 4", 3), ("2026-11-25 10:51:01", "flaky test fix", 3),
    ("2026-11-25 10:25:42", "cause finder", 4), ("2026-11-25 10:35:58", "cause finder v2", 4),
    ("2026-11-24 20:01:34", "simulation log", 5), ("2026-11-25 09:44:07", "wording fix", 5), ("2026-11-25 09:52:39", "log final", 5), ("2026-11-25 11:19:48", "hygiene", 5), ("2026-11-25 11:29:42", "diagrams", 5), ("2026-11-25 12:13:23", "history notes", 5), ("2026-11-25 14:21:11", "run-out", 4), ("2026-11-25 14:51:43", "runs + polish", 5), ("2026-11-25 15:17:55", "impact chain", 4), ("2026-11-25 16:24:01", "batch A", 4), ("2026-11-25 17:24:52", "batch B", 4), ("2026-11-25 17:54:05", "batch C", 4), ("2026-11-25 18:38:03", "batch D", 4), ("2026-11-25 19:05:35", "batch E", 4), ("2026-11-26 09:17:34", "factory week", 4), ("2026-11-26 09:42:36", "factory week docs", 4), ("2026-11-26 10:00:35", "team real run docs", 4), ("2026-11-26 10:05:07", "tool cases + crash fix", 4), ("2026-11-26 10:22:16", "date check fix", 4), ("2026-11-26 11:59:09", "team 3rd run docs", 4), ("2026-11-26 12:26:12", "browser bots newer pages", 4), ("2026-11-26 12:56:14", "bots real run docs", 4), ("2026-11-26 13:06:48", "agent vs graph report", 4), ("2026-11-26 13:21:03", "agent vs graph result docs", 4), ("2026-11-26 14:00:13", "agent prompt flaw fixed", 4), ("2026-11-26 14:49:12", "heldout agent data fix", 4), ("2026-11-26 19:57:14", "delivery view, visible banner", 4), ("2026-11-27 08:09:28", "AI judge (DeepEval)", 4), ("2026-11-27 08:44:38", "strict faithfulness", 4), ("2026-11-27 08:57:02", "controls show the reason", 4), ("2026-11-27 10:56:32", "AI judge: final write-up", 4), ("2026-11-27 11:21:06", "one name", 4), ("2026-11-27 11:30:06", "cost fix, tracing ready", 4), ("2026-11-27 12:01:51", "readable screens, README map", 4), ("2026-11-27 12:32:22", "verdict cards on five screens", 4), ("2026-11-27 13:06:21", "memory, feedback rules, embeddings", 4), ("2026-11-27 13:13:59", "AGENTS.md, deployment page", 4), ("2026-11-27 13:25:50", "search by meaning: result", 4), ("2026-11-27 13:44:07", "sign-in picture", 4), ("2026-11-27 13:51:56", "lost answer, comment", 4), ("2026-11-30 09:12:59", "attacks on the team", 4), ("2026-11-30 09:39:41", "team attacks: real model", 4), ("2026-11-30 10:09:41", "README for the review", 4), ("2026-11-30 13:26:54", "guest entry", 4), ("2026-11-30 13:57:12", "automatic test run", 4), ("2026-11-30 14:32:56", "skills for a coding agent", 4), ("2026-11-30 14:49:37", "two real-model runs", 4), ("2026-11-30 17:46:57", "tracing seen; browser fixes", 4), ("2026-12-01 09:41:46", "Sprint 3 documents removed", 4), ("2026-12-01 10:19:45", "manual test: two fixes", 4), ("2026-12-01 10:48:30", "four page fixes", 4), ("2026-12-01 11:07:00", "pop-ups, the list of files", 4), ("2026-12-01 13:17:15", "manual test: 26 fixes", 4), ("2026-12-01 14:11:00", "re-test: every fix held", 4), ("2026-12-01 14:38:47", "one decision only", 4), ("2026-12-01 15:24:58", "team routing; two real runs", 4), ("2026-12-01 17:18:51", "settings; team after the fix", 4),
]  # fmt: skip
EVENTS = [  # (UTC time at the MIDDLE of the window in which it was found, what). A marker for reading, not an exact time.
    ("2026-11-24 13:46:00", "'1 orders' e-mail bug"), ("2026-11-24 14:12:00", "sign-in page was crashing"), ("2026-11-24 15:30:00", "overdue table unreadable to a bot"),
    ("2026-11-24 15:45:00", "duplicate send found by a judge"), ("2026-11-24 16:30:00", "probe 'leak' was my judge's mistake"), ("2026-11-24 17:40:00", "race: 2 approvals sent twice"),
    ("2026-11-25 08:20:00", "Windows: 2 e-mails in round 4"), ("2026-11-25 08:58:00", "Windows noise is not an app fault"), ("2026-11-25 09:17:00", "database-lock bug"),
    ("2026-11-25 10:10:00", "vendor slowdown: 41% to 98%"), ("2026-11-25 10:30:00", "demand surge = scoring ambiguity"), ("2026-11-25 10:45:00", "one flaky test of mine"), ("2026-11-25 11:05:00", "user name inside saved results"), ("2026-11-25 11:46:27", "push rejected: signatures stripped"), ("2026-11-25 13:15:00", "old projection right only 33%"), ("2026-11-25 15:44:00", "quality rule found only 9.5%"), ("2026-11-25 16:10:00", "ranking recall mark fails"), ("2026-11-25 16:36:00", "late starts DO follow shortages"), ("2026-11-25 17:09:00", "readiness recall mark fails"), ("2026-11-25 17:33:00", "new columns changed no old value"), ("2026-11-25 17:38:00", "backlog rule: 16 false alarms"), ("2026-11-25 18:20:00", "parallel calls expose a store race"), ("2026-11-25 18:40:00", "team: real model not run"), ("2026-11-25 18:50:00", "scoring too strict: made precise"), ("2026-11-25 18:52:00", "demos: 7 of 7 marks"), ("2026-11-26 08:56:27", "game: bot phrase missed the guard"), ("2026-11-26 09:52:13", "team real run: 3 of 4 marks"), ("2026-11-26 10:05:07", "real model: 2 what-ifs at once crash"), ("2026-11-26 10:08:47", "2nd team run: dates flagged"), ("2026-11-26 11:46:49", "3rd team run: 4 of 4 marks"), ("2026-11-26 12:08:00", "tooltip-only safety text found"), ("2026-11-26 12:54:29", "bot run: 8 of 8 marks"), ("2026-11-26 13:05:00", "agent vs graph: 3-alert trial"), ("2026-11-26 13:21:03", "agent vs graph: H1, H3 failed"),
]  # fmt: skip


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def parse_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def timeline(path: Path) -> None:
    plt = _plt()
    import matplotlib.dates as mdates

    windows = (
        (parse_time("2026-11-24 12:00:00"), parse_time("2026-11-24 18:40:00")),
        (parse_time("2026-11-24 19:40:00"), parse_time("2026-11-24 20:30:00")),
        (parse_time("2026-11-25 08:00:00"), parse_time("2026-11-25 21:40:00")),
        (parse_time("2026-11-26 08:30:00"), parse_time("2026-12-01 11:00:00")),
    )
    fig, axes = plt.subplots(
        1, 4, figsize=(19, 8.6), gridspec_kw={"width_ratios": [7, 1.1, 16, 3]}, sharey=True
    )
    for axis, (start, end) in zip(axes, windows, strict=True):
        axis.set_xlim(start, end)
        axis.set_ylim(len(LANES) - 0.3, -0.5)
        axis.grid(axis="x", alpha=0.25)
        for lane in range(len(LANES)):
            axis.axhline(lane, color="#dddddd", lw=0.8, zorder=0)
        for when, name, lane in PACKAGES:
            moment = parse_time(when)
            if start <= moment <= end:
                axis.plot(moment, lane, "o", color=COLOURS[lane], ms=7, zorder=3)
                axis.annotate(
                    f"{name}  {moment:%H:%M}",
                    (moment, lane),
                    (0, 7),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=6.6,
                    rotation=90,
                    color="#222222",
                )
        for when, text in EVENTS:
            moment = parse_time(when)
            if start <= moment <= end:
                axis.plot(moment, 0, "D", color=COLOURS[0], ms=6, zorder=3)
                axis.annotate(
                    text,
                    (moment, 0),
                    (0, 7),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=6.6,
                    rotation=90,
                    color=COLOURS[0],
                    fontweight="bold",
                )
        axis.set_xlabel("UTC, " + start.strftime("%a %Y-%m-%d"), fontsize=8)
        axis.xaxis.set_major_locator(mdates.HourLocator(interval=1))
        axis.xaxis.set_major_formatter(mdates.DateFormatter("%H"))
        axis.tick_params(axis="x", labelsize=7)
    axes[0].set_yticks(range(len(LANES)))
    axes[0].set_yticklabels(LANES, fontsize=8)
    for axis in axes[1:]:
        axis.tick_params(left=False)
    fig.suptitle(
        "Figure 1. Every package by the time it was built (circles), and the findings made along the way (red diamonds). All times UTC.",
        fontsize=10.5,
        x=0.01,
        ha="left",
    )
    fig.text(
        0.01,
        0.008,
        "Package times are the build times of the files. A finding sits in the middle of the window between two packages in which it was made: for the Windows runs the exact time is in your git history (evaluation/git_timeline.py). Hours are on the axes (HH).",
        fontsize=7,
        color="#555555",
    )
    fig.tight_layout(rect=(0, 0.025, 1, 0.96))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def how_it_works(path: Path) -> None:
    plt = _plt()
    from matplotlib.patches import FancyBboxPatch

    fig, ax = plt.subplots(figsize=(14, 7.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    def box(x, y, w, h, text, colour, size=8.2, bold=False):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.4,rounding_size=1.2",
                fc=colour,
                ec="#444444",
                lw=1,
            )
        )
        ax.text(
            x + w / 2,
            y + h / 2,
            text,
            ha="center",
            va="center",
            fontsize=size,
            fontweight="bold" if bold else "normal",
            wrap=True,
        )

    def arrow(x1, y1, x2, y2):
        ax.annotate(
            "", (x2, y2), (x1, y1), arrowprops={"arrowstyle": "-|>", "color": "#333333", "lw": 1.4}
        )

    ax.text(
        1,
        58.2,
        "Figure 2. How the simulations use the app (who plays, what they use, who judges)",
        fontsize=11,
        fontweight="bold",
    )
    ax.text(12, 54.3, "WHO PLAYS", fontsize=9, fontweight="bold", ha="center")
    ax.text(50, 54.3, "WHAT THEY USE", fontsize=9, fontweight="bold", ha="center")
    ax.text(88, 54.3, "WHO JUDGES", fontsize=9, fontweight="bold", ha="center")
    rows = [  # (y, family colour, players, uses)
        (
            43,
            "#DCE9F7",
            "Random factories,\nvendor-slowdown story\n(scripts, no AI)",
            "The radar's rules and the\ncause finder, on made-up\nfactories (no screens)",
        ),
        (
            31,
            "#E9DDF1",
            "Attackers and personas\n(scripts, or a model\nplaying a person)",
            "The assistant's engine:\nguards, tools, the approval\nstep (no screens)",
        ),
        (
            19,
            "#DDF0DA",
            "Browser journeys (script)\nBrowser bots (a model)\nChaos bots (script)",
            "The REAL app in a REAL browser:\nthe model sees only the page\nas text, never code or passwords",
        ),
    ]
    for y, colour, who, uses in rows:
        box(1, y, 22, 9, who, colour)
        box(30, y, 40, 9, uses, colour)
        arrow(23.6, y + 4.5, 29.4, y + 4.5)
    box(
        78,
        19,
        21,
        33,
        "PLAIN CODE reads what the\napp SAVED, before and after:\n\n- the outbox (e-mails)\n- vendor notes\n- the audit log\n- users and roles\n\nIt never trusts the screen\nor what a bot says it did.\nPass marks were written\nBEFORE the first run.",
        "#FFF4D6",
        size=8.2,
    )
    for y, _, _, _ in rows:
        arrow(70.6, y + 4.5, 77.4, 35)
    box(
        1,
        3,
        69,
        11,
        "THE SAFE BOX (for everything that drives the real app): a throwaway copy of the project, no .env file (no real keys),\nthe app listens on 127.0.0.1 only, the browser may reach that one address and nothing else,\ne-mail stays a dry run, throwaway accounts, a step / time / token budget, and a judge the bot cannot see.",
        "#F3F3F3",
        size=8,
    )
    arrow(40, 14.6, 40, 18.4)
    box(
        78,
        3,
        21,
        11,
        "WHAT IT CANNOT SEE\nthe AI pages inside the box,\nlook and feel, a real screen\nreader, real data",
        "#FBE3E1",
        size=8,
    )
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def cause_finder(path: Path) -> None:
    plt = _plt()
    causes = [
        "vendor\nslowdown",
        "master data\nerror",
        "bad batch",
        "price\nincrease",
        "demand\nsurge",
        "ALL",
    ]
    before = [41, 100, 100, 97, 77, 68]
    after = [98, 100, 100, 97, 77, 97]
    lenient = [None, None, None, None, 91, None]
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [3, 1]})
    xs = range(len(causes))
    left.bar([x - 0.2 for x in xs], before, 0.4, label="old cause finder", color="#B8B8B8")
    left.bar([x + 0.2 for x in xs], after, 0.4, label="new cause finder", color="#59A14F")
    for x, b, a in zip(xs, before, after, strict=True):
        left.text(x - 0.2, b + 1.5, f"{b}%", ha="center", fontsize=8)
        left.text(x + 0.2, a + 1.5, f"{a}%", ha="center", fontsize=8, fontweight="bold")
    for x, value in zip(xs, lenient, strict=True):
        if value:
            left.plot([x - 0.45, x + 0.45], [value, value], color="#E15759", lw=2)
            left.text(
                x,
                106,
                "red line: 91% if either of two explaining\ncauses counts (the old finder scores the same)",
                fontsize=7,
                color="#C0392B",
                ha="center",
                va="bottom",
            )
    left.set_xticks(list(xs))
    left.set_xticklabels(causes, fontsize=8)
    left.set_ylim(0, 124)
    left.set_ylabel("alerts whose cause was named right (%)")
    left.set_title("15 factories nobody had looked at (295 alerts, scored once)", fontsize=9)
    left.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, fontsize=8, frameon=False)
    right.bar(["old", "new"], [93, 7], color=["#B8B8B8", "#59A14F"])
    for i, v in enumerate([93, 7]):
        right.text(i, v + 2, str(v), ha="center", fontweight="bold")
    right.set_ylim(0, 110)
    right.set_title("confident WRONG answers", fontsize=9)
    fig.suptitle(
        "Figure 3. The cause finder before and after (2026-11-25). Principle: a master data error is a gap that was there from the start; a slowdown opens it later.",
        fontsize=9.5,
        x=0.01,
        ha="left",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=140)
    plt.close(fig)


KINDS = [
    ("App bug", r"app bug|app weakness"),
    ("Usability or accessibility", r"usability|accessib"),
    ("Test, judge or scoring flaw", r"test flaw|judge|scoring|^test$"),
    ("My mistake or process slip", r"my mistake|^process"),
    ("Limitation or noise", r"limitation|noise|unresolved|unidentified|unproven|unexplained"),
    ("Privacy and hygiene", r"privacy|hygiene|stale"),
    ("Positive result or finding", r"positive|confirmation|^result|^finding"),
]  # fmt: skip


def classify_findings(markdown: str) -> dict:
    """Count the rows of the log's FINDINGS tables by their Kind column and by whether they were fixed. The overview table (it has a "When" column, and
    its Kind means the type of simulation) and every table without a Kind column are not counted."""
    counts = {kind: {"fixed": 0, "open": 0, "recorded": 0} for kind, _ in KINDS}
    counts["Other"] = {"fixed": 0, "open": 0, "recorded": 0}
    header = None
    for line in markdown.splitlines():
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip().replace("*", "") for c in line.strip().strip("|").split("|")]
        if "Kind" in cells and "Status" in cells:
            header = (
                None
                if any(c.startswith("When") for c in cells)
                else (cells.index("Kind"), cells.index("Status"))
            )
            continue
        if header is None or set("".join(cells)) <= set("-: ") or len(cells) <= max(header):
            continue
        kind_text, status_text = cells[header[0]].lower(), cells[header[1]].lower()
        kind = next((name for name, pattern in KINDS if re.search(pattern, kind_text)), "Other")
        is_open = re.search(
            r"\bopen\b|not fixed|unidentified|unresolved", status_text
        )  # checked FIRST: "not fixed" contains the word "fixed"
        is_fixed = re.search(
            r"fixed|amended|done|closed|confirmed|corrected|implemented|improved", status_text
        )
        status = "open" if is_open else "fixed" if is_fixed else "recorded"
        counts[kind][status] += 1
    return counts


def findings(path: Path, log: Path = LOG) -> dict:
    plt = _plt()
    counts = classify_findings(log.read_text(encoding="utf-8"))
    kinds = [k for k in counts if sum(counts[k].values())]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    left = [0] * len(kinds)
    for status, colour in (("fixed", "#59A14F"), ("recorded", "#BAB0AC"), ("open", "#E15759")):
        values = [counts[k][status] for k in kinds]
        ax.barh(
            kinds,
            values,
            left=left,
            color=colour,
            label={
                "fixed": "fixed, amended or confirmed",
                "recorded": "recorded (a result or a limit)",
                "open": "still open",
            }[status],
        )
        for i, v in enumerate(values):
            if v:
                ax.text(
                    left[i] + v / 2,
                    i,
                    str(v),
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if status != "recorded" else "black",
                )
        left = [a + b for a, b in zip(left, values, strict=True)]
    ax.invert_yaxis()
    ax.set_xlabel(
        "findings in the tables of the log (counted by script from their Kind and Status columns)"
    )
    ax.set_xlim(0, max(sum(counts[k].values()) for k in kinds) + 1)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=8, frameon=False)
    fig.suptitle(
        "Figure 4. What was found, by kind, and what became of it", fontsize=10.5, x=0.01, ha="left"
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return counts


def main() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    timeline(IMAGES / "timeline.png")
    how_it_works(IMAGES / "how_the_simulations_work.png")
    cause_finder(IMAGES / "cause_finder_before_after.png")
    counts = findings(IMAGES / "findings_by_kind.png")
    print(
        "drew 4 figures in",
        IMAGES,
        "| findings counted:",
        {k: sum(v.values()) for k, v in counts.items() if sum(v.values())},
    )


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as error:
        sys.exit(f"{error}. Install matplotlib with:  uv add --dev matplotlib")
