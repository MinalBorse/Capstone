# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The figures of docs/SIMULATION_AND_TESTING_LOG.md and the git timeline: the pictures exist and are the ones the log shows, the numbers in them agree with the
log's own tables, the findings counter reads the tables correctly (an open item is never counted as fixed), and the git timeline script reads git's output.
"""

import re
from datetime import UTC
from pathlib import Path

import pytest

from evaluation import git_timeline, make_diagrams

ROOT = Path(__file__).resolve().parents[2]
LOG = (ROOT / "docs" / "SIMULATION_AND_TESTING_LOG.md").read_text(encoding="utf-8")
FIGURES = [
    "timeline.png",
    "how_the_simulations_work.png",
    "cause_finder_before_after.png",
    "findings_by_kind.png",
]


@pytest.mark.parametrize("name", FIGURES)
def test_every_figure_exists_is_a_real_picture_and_is_shown_in_the_log_with_a_description(name):
    data = (ROOT / "docs" / "images" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20_000  # a real PNG, not an empty file
    shown = re.search(rf"!\[(Figure \d\.[^\]]{{30,}})\]\(images/{re.escape(name)}\)", LOG)
    assert shown, f"{name} is not shown in the log with an alt text that starts with 'Figure N.'"


def test_the_package_times_in_the_figure_are_exactly_the_times_in_the_log_table():
    missing = []
    for when, name, _ in make_diagrams.PACKAGES:
        date, time = when.split(" ")
        if f"| {date} | {time} |" not in LOG:
            missing.append((when, name))
    assert missing == [], (
        f"the figure draws these times but the log table does not list them: {missing}"
    )


def test_the_log_table_has_no_rounded_times_left():
    assert "about 08:46" not in LOG and not re.search(r"\| 2026-11-25, about", LOG)


SAMPLE = """
| # | What | Kind | When | Status |
|---|---|---|---|---|
| X | an overview row | chaos | now | done |

| # | Finding | Kind | Status |
|---|---|---|---|
| 1 | a bug | **app bug** | fixed in the next package |
| 2 | a bug not yet dealt with | app bug (in my own fix) | **not fixed**: needs a change |
| 3 | a limit | limitation | recorded |
| 4 | a decision | finding about my own scoring | recorded: not changed |
| 5 | a font | limitation (privacy) | **open**: not changed |
| 6 | a slip | my mistake / process | fixed |
| 7 | something else | strange | fixed |
"""


def test_the_findings_counter_skips_the_overview_table_and_never_counts_an_open_item_as_fixed():
    counts = make_diagrams.classify_findings(SAMPLE)
    assert sum(sum(v.values()) for v in counts.values()) == 7  # the overview row is not a finding
    assert counts["App bug"] == {
        "fixed": 1,
        "open": 1,
        "recorded": 0,
    }  # "not fixed" contains "fixed": it must still be open
    assert counts["Limitation or noise"] == {"fixed": 0, "open": 1, "recorded": 1}
    assert (
        counts["Test, judge or scoring flaw"]["recorded"] == 1
        and counts["My mistake or process slip"]["fixed"] == 1
        and counts["Other"]["fixed"] == 1
    )


def test_in_the_real_log_every_app_bug_is_fixed_and_exactly_the_known_items_are_open():
    counts = make_diagrams.classify_findings(LOG)
    # One app bug open since 2026-12-07: the price-list crash on a change of more than 50% (A67-5), found by the author's hand test and
    # left while the code is frozen, at her decision. Until then every app bug was fixed. When it is fixed, this goes back to 0.
    assert (
        counts["App bug"]["fixed"] >= 9
        and counts["App bug"]["open"] == 1
        and counts["App bug"]["recorded"] == 0
    )
    # 10 since 2026-12-07 (A67-5); 9 from 2026-12-03 14:45 UTC: the coding-agent task page was removed at the author's request, which closes A46-4 (A65-1).
    assert (
        sum(v["open"] for v in counts.values()) == 10
    )  # 10 from 2026-12-02 15:05 UTC: the runs at GitHub were seen (A45-3 closed by A62-1); the LangSmith upgrade (A61-7) stays open. The cost display, the draft code, the Google fonts, the picture-only tables: if this changes, the Figure 4 caption must change too


def test_the_figures_can_be_redrawn(tmp_path):
    pytest.importorskip("matplotlib")
    for draw, name in (
        (make_diagrams.timeline, "t.png"),
        (make_diagrams.how_it_works, "h.png"),
        (make_diagrams.cause_finder, "c.png"),
    ):
        draw(tmp_path / name)
        assert (tmp_path / name).stat().st_size > 20_000
    counts = make_diagrams.findings(
        tmp_path / "f.png", ROOT / "docs" / "SIMULATION_AND_TESTING_LOG.md"
    )
    assert (tmp_path / "f.png").stat().st_size > 15_000 and sum(
        sum(v.values()) for v in counts.values()
    ) >= 55


OUTPUT = "2cfe7f5|2026-11-25T11:31:07+01:00|Flaky test fix\nabc1234|2026-11-24T14:03:11+01:00|Persona run | with a bar in it\nnot a commit line\n"


def test_the_git_timeline_reads_git_output_in_local_time_and_in_utc_and_survives_a_bar_in_a_message():
    commits = git_timeline.parse(OUTPUT)
    assert [c["hash"] for c in commits] == ["2cfe7f5", "abc1234"]  # the order git printed them in
    assert (
        commits[0]["utc"].tzinfo == UTC
        and commits[0]["utc"].strftime("%H:%M") == "10:31"
        and commits[0]["local"].strftime("%H:%M") == "11:31"
    )
    assert commits[1]["subject"] == "Persona run | with a bar in it"
    text = git_timeline.to_markdown(commits)
    assert (
        "| `2cfe7f5` | 2026-11-25 | 10:31:07 |" in text
        and "Persona run / with a bar in it" in text
        and "2 commits" in text
    )
