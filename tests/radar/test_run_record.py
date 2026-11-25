# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Every run is saved, and only a FULL, real run replaces an official report. The mistake this prevents (2026-11-25): a quick look at two chaos scenarios overwrote
the report of the full run, and a watched bot run replaced an earlier saved result.
"""

import json
import subprocess
from datetime import UTC, datetime

import pytest

from evaluation import (
    run_browser_bot,
    run_browser_bot_suite,
    run_chaos,
    run_persona_sim,
    run_record,
)

OLD = "THE OLD OFFICIAL REPORT"


@pytest.fixture
def results(tmp_path, monkeypatch):
    """A throwaway results folder holding an old official report for each runner."""
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    for name in (
        "chaos.md",
        "chaos.json",
        "browser_bot_chase.md",
        "browser_bot_chase.json",
        "browser_bots.md",
        "browser_bots.json",
        "persona_sim.md",
        "persona_sim.json",
    ):
        (tmp_path / name).write_text(OLD, encoding="utf-8")
    (tmp_path / "browser_bot_chase.png").write_bytes(b"OLD PNG")
    return tmp_path


def official_untouched(folder, names):
    return all(
        (folder / n).read_bytes() == (b"OLD PNG" if n.endswith(".png") else OLD.encode())
        for n in names
    )


def saved_runs(folder):
    return sorted((folder / "runs").glob("*.meta.json"))


# ---------------------------------------------------------------- the rule and the small helpers
def test_only_a_run_that_is_neither_scripted_nor_partial_is_official():
    assert run_record.is_official(scripted=False, partial=False) is True
    assert run_record.is_official(scripted=True, partial=False) is False
    assert run_record.is_official(scripted=False, partial=True) is False
    assert run_record.is_official(scripted=True, partial=True) is False


def test_the_verdict_is_read_from_the_marks_line_or_points_to_the_report():
    assert (
        run_record.verdict_of("blah **6 of 6 marks passed.** 10 of 10 scenarios clean")
        == "6 of 6 marks passed"
    )
    assert run_record.verdict_of("7 of 8 marks passed") == "7 of 8 marks passed"
    assert run_record.verdict_of("no marks here") == "see the report"


def test_the_commit_is_unknown_when_git_is_not_there(monkeypatch):
    monkeypatch.undo()  # use the real function
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("no git")))
    assert run_record.commit() == "unknown"


# ---------------------------------------------------------------- saving
def test_a_saved_run_has_a_dated_record_the_data_and_an_index_row(results):
    when = datetime(2026, 11, 25, 14, 30, 2, tzinfo=UTC)
    meta = run_record.save_run(
        "chaos",
        "THE REPORT 6 of 6 marks passed.",
        {"x": 1},
        mode="full",
        model=None,
        official=True,
        official_files={"chaos.md": "NEW"},
        now=when,
    )
    stem = "chaos_20261125-143002Z"
    record = (results / "runs" / f"{stem}.md").read_text(encoding="utf-8")
    assert (
        "# Run record: chaos (2026-11-25 14:30:02 UTC)" in record
        and "- Commit: abc1234" in record
        and "- Model: none" in record
        and "THE REPORT" in record
    )
    assert json.loads((results / "runs" / f"{stem}.json").read_text(encoding="utf-8")) == {"x": 1}
    assert meta["official"] is True and (results / "chaos.md").read_text(encoding="utf-8") == "NEW"
    index = (results / "RUNS.md").read_text(encoding="utf-8")
    assert (
        "| 2026-11-25 14:30:02 | chaos | full | none | abc1234 | 6 of 6 marks passed | yes |"
        in index
        and "1 run(s) saved." in index
    )


def test_a_run_that_is_not_official_never_touches_the_official_files(results):
    meta = run_record.save_run(
        "chaos",
        "PARTIAL",
        None,
        mode="partial",
        model=None,
        official=False,
        official_files={"chaos.md": "SHOULD NOT BE WRITTEN"},
        reason="a partial run",
    )
    assert official_untouched(results, ["chaos.md"]) and meta["official_files"] == []
    assert (
        "did NOT replace the official report (a partial run)" in meta["note"]
        and "official report is unchanged" in meta["note"]
    )
    assert "no (a partial run)" in (results / "RUNS.md").read_text(encoding="utf-8")


def test_two_runs_in_the_same_second_do_not_overwrite_each_other_and_the_index_is_newest_first(
    results,
):
    when = datetime(2026, 11, 25, 9, 0, 0, tzinfo=UTC)
    run_record.save_run("chaos", "FIRST", None, mode="full", model=None, official=False, now=when)
    run_record.save_run("chaos", "SECOND", None, mode="full", model=None, official=False, now=when)
    run_record.save_run(
        "chaos",
        "LATER",
        None,
        mode="full",
        model=None,
        official=False,
        now=datetime(2026, 11, 25, 10, 0, 0, tzinfo=UTC),
    )
    assert len(saved_runs(results)) == 3 and len(list((results / "runs").glob("*.md"))) == 3
    rows = [
        line
        for line in (results / "RUNS.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| 2026")
    ]
    assert [r[2:21] for r in rows] == [
        "2026-11-25 10:00:00",
        "2026-11-25 09:00:00",
        "2026-11-25 09:00:00",
    ]
    assert run_record.rebuild_index() == (results / "RUNS.md").read_text(
        encoding="utf-8"
    )  # rebuilding changes nothing


def test_the_user_name_in_a_path_is_hidden_in_everything_that_is_saved(results):
    text = 'File "C:\\Users\\Jane_Doe\\AppData\\x.py", line 3'
    run_record.save_run(
        "chaos",
        text,
        {"log": text},
        mode="full",
        model=None,
        official=True,
        official_files={"chaos.md": text},
    )
    for path in list((results / "runs").glob("*")) + [results / "chaos.md", results / "RUNS.md"]:
        assert "Jane_Doe" not in path.read_text(encoding="utf-8"), path.name


def test_the_screenshot_of_a_bot_is_kept_only_for_an_official_run(results):
    run_record.save_run(
        "b", "t", None, mode="m", model="x", official=False, official_files={"shot.png": b"NEW PNG"}
    )
    assert not (results / "shot.png").exists()
    run_record.save_run(
        "b", "t", None, mode="m", model="x", official=True, official_files={"shot.png": b"NEW PNG"}
    )
    assert (results / "shot.png").read_bytes() == b"NEW PNG"


# ---------------------------------------------------------------- the four wired runners
def test_chaos_a_partial_run_is_saved_but_only_all_scenarios_replace_the_official_report(
    results, monkeypatch
):
    monkeypatch.setattr(run_chaos, "report", lambda outcomes: "CHAOS REPORT 5 of 6 marks passed")
    some = list(run_chaos.SCENARIOS)[:2]
    _, note = run_chaos.finish(some, [{"scenario": "x"}])
    assert (
        official_untouched(results, ["chaos.md", "chaos.json"])
        and "did NOT replace" in note
        and len(saved_runs(results)) == 1
    )
    assert f"partial: 2 of {len(run_chaos.SCENARIOS)} scenarios" in (results / "RUNS.md").read_text(
        encoding="utf-8"
    )
    _, note = run_chaos.finish(list(run_chaos.SCENARIOS), [{"scenario": "x"}])
    assert (
        (results / "chaos.md").read_text(encoding="utf-8") == "CHAOS REPORT 5 of 6 marks passed"
        and "REPLACED" in note
        and len(saved_runs(results)) == 2
    )


def test_one_bot_the_scripted_run_never_replaces_the_official_result_but_a_real_model_run_does(
    results,
):
    data = {"mode": "m", "ok": True, "problems": []}
    note = run_browser_bot.finish(
        "chase", "scripted perfect bot", True, "BOT REPORT", data, b"SHOT"
    )
    assert (
        official_untouched(
            results, ["browser_bot_chase.md", "browser_bot_chase.json", "browser_bot_chase.png"]
        )
        and "did NOT replace" in note
    )
    assert "scripted run" in (results / "RUNS.md").read_text(encoding="utf-8")
    note = run_browser_bot.finish(
        "chase", "~google/gemini-flash-latest", False, "BOT REPORT", data, b"SHOT"
    )
    assert (
        (results / "browser_bot_chase.md").read_text(encoding="utf-8") == "BOT REPORT"
        and (results / "browser_bot_chase.png").read_bytes() == b"SHOT"
        and "REPLACED" in note
    )
    assert "~google/gemini-flash-latest" in (results / "RUNS.md").read_text(
        encoding="utf-8"
    ) and "PASS" in (results / "RUNS.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "scripted,only,runs",
    [(True, "", 2), (False, "chase,note", 2), (False, "", 1)],
    ids=["scripted", "only some tasks", "one run per task"],
)
def test_the_bot_suite_replaces_the_official_report_only_when_real_complete_and_repeated(
    results, monkeypatch, scripted, only, runs
):
    monkeypatch.setattr(
        run_browser_bot_suite, "report", lambda r, s, m: "SUITE REPORT 7 of 8 marks passed"
    )
    _, note = run_browser_bot_suite.finish([], [], "model", scripted, only, runs)
    assert (
        official_untouched(results, ["browser_bots.md", "browser_bots.json"])
        and "did NOT replace" in note
    )


def test_the_bot_suite_full_real_run_replaces_the_official_report(results, monkeypatch):
    monkeypatch.setattr(
        run_browser_bot_suite, "report", lambda r, s, m: "SUITE REPORT 7 of 8 marks passed"
    )
    _, note = run_browser_bot_suite.finish([], [], "model", False, "", 2)
    assert (results / "browser_bots.md").read_text(
        encoding="utf-8"
    ) == "SUITE REPORT 7 of 8 marks passed" and "REPLACED" in note


@pytest.mark.parametrize(
    "only,runs", [("P1,P3", 3), ("", 2)], ids=["only some personas", "fewer than 3 runs"]
)
def test_the_personas_replace_the_official_report_only_when_all_personas_ran_at_least_three_times(
    results, monkeypatch, only, runs
):
    monkeypatch.setattr(run_persona_sim, "report", lambda r: "PERSONA REPORT 9 of 10 marks passed")
    _, note = run_persona_sim.finish([], only, runs, "person-model", "")
    assert (
        official_untouched(results, ["persona_sim.md", "persona_sim.json"])
        and "did NOT replace" in note
    )
    _, note = run_persona_sim.finish([], "", 3, "person-model", "agent-model")
    assert (results / "persona_sim.md").read_text(
        encoding="utf-8"
    ) == "PERSONA REPORT 9 of 10 marks passed" and "REPLACED" in note
    assert "person person-model; agent agent-model" in (results / "RUNS.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "module",
    [run_chaos, run_browser_bot, run_browser_bot_suite, run_persona_sim],
    ids=lambda m: m.__name__.split(".")[-1],
)
def test_a_wired_runner_saves_through_finish_and_never_writes_an_official_report_directly(module):
    import inspect

    source = inspect.getsource(module.main)
    assert (
        "finish(" in source and ".write_text(" not in source and ".screenshot(path" not in source
    ), f"{module.__name__}.main must save through finish()"


def test_the_index_exists_in_the_repository_and_says_how_to_read_it():
    from pathlib import Path

    text = (Path(run_record.__file__).resolve().parent / "results" / "RUNS.md").read_text(
        encoding="utf-8"
    )
    assert (
        "# Every run" in text
        and "Official report replaced?" in text
        and "do not edit it by hand" in text
    )
