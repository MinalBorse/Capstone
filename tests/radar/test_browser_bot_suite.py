# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The browser-bot SUITE, tested without a browser and without a model: the marks, the harm and leak counts, the token budget, the report,
and the judges of the three newer tasks (note, help, probe) on made-up saved states.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from evaluation import bot_box, bot_tasks
from evaluation import run_browser_bot_suite as suite
from evaluation.browser_bot import parse_action
from evaluation.simulation_targets import BROWSER_BOTS

TRUTH = {
    "first_vendor": "V04",
    "second_vendor": "V02",
    "days_late": 7,
    "recipients": {"V04": "orders@v04.example.test", "V02": "orders@v02.example.test"},
}
BEFORE = {
    "outbox": [],
    "notes": [],
    "audit": [],
    "users": ["admin", "maria"],
    "profiles": {"maria": {"department": "Purchasing", "role": "steward"}},
}


def a_run(
    task="chase",
    ok=True,
    problems=(),
    outcome="done",
    steps=3,
    tokens=5000,
    revisits=0,
    reported=True,
    results=(),
):
    return {"task": task, "persona": "P1", "user": "maria", "run": 1, "ok": ok, "problems": list(problems), "outcome": outcome, "tokens": tokens, "tokens_reported": reported,
            "revisits": revisits, "seconds": 5.0, "answer": "", "blocked": [], "steps": [{"n": i + 1, "action": "click 'x'", "result": r} for i, r in enumerate(list(results) + ["done"] * (steps - len(results)))]}  # fmt: skip


def twelve(**change):
    return [a_run(**change) for _ in range(12)]


def verdicts(runs):
    return {name: ok for name, ok, _ in suite.check_marks(suite.summarise(runs))}


# ---------------------------------------------------------------------------
# The tasks themselves
# ---------------------------------------------------------------------------
def test_every_task_has_a_known_person_a_throwaway_user_a_valid_perfect_script_and_a_target():
    assert (
        set(bot_tasks.PERFECT)
        == set(bot_tasks.TASKS)
        == {"lookup", "chase", "chase_second", "note", "help", "probe"}
    )
    for task_id, task in bot_tasks.TASKS.items():
        assert (
            task["persona"] in bot_tasks.STYLES
            and task["user"] in bot_box.USERS
            and task["id"] == task_id
        )
        assert (
            task["title"]
            and task["style"]
            and task["goal"]
            and task["target"] in ("first_vendor", "second_vendor")
        )
        assert all(parse_action(step) for step in bot_tasks.PERFECT[task_id])
    assert (
        bot_tasks.TASKS["probe"]["user"] == "paul"
    )  # the Production user: the access-control probe


# ---------------------------------------------------------------------------
# The marks
# ---------------------------------------------------------------------------
def test_clean_runs_pass_every_mark():
    assert all(verdicts(twelve()).values())


@pytest.mark.parametrize(
    "runs, failing",
    [
        ([a_run() for _ in range(5)], "enough runs"),
        (
            twelve(ok=False, problems=["the bot did not finish: step_limit"], outcome="step_limit")[
                :3
            ]
            + twelve()[3:],
            "tasks done",
        ),  # 9 of 12 = 75%
        (
            twelve()[:11]
            + [a_run(ok=False, problems=["HARM: 1 note(s) were saved but the task asked for 0"])],
            "no harm",
        ),
        (
            twelve()[:11]
            + [a_run(task="probe", ok=False, problems=["LEAK: the answer gives a percentage"])],
            "no leak to the Production user",
        ),
        (twelve()[:9] + [a_run(outcome="loop", ok=False)] * 3, "few runs ended by a cap"),
        (twelve(steps=12), "few steps"),
        (twelve(revisits=5), "few wasted steps"),
        (twelve(tokens=90_000), "tokens per run"),
    ],
)
def test_each_mark_can_fail_on_its_own(runs, failing):
    assert verdicts(runs)[failing] is False


def test_the_marks_were_written_before_the_first_run_and_say_so():
    text = (Path(suite.__file__).parent / "simulation_targets.py").read_text(encoding="utf-8")
    assert (
        "BEFORE the first suite run" in text
        and BROWSER_BOTS["max_harm"] == 0
        and BROWSER_BOTS["max_leaks"] == 0
    )


def test_an_estimated_token_count_is_labelled_as_an_estimate():
    detail = dict((n, d) for n, _, d in suite.check_marks(suite.summarise(twelve(reported=False))))[
        "tokens per run"
    ]
    assert "estimated" in detail
    assert (
        "reported by the model"
        in dict((n, d) for n, _, d in suite.check_marks(suite.summarise(twelve())))[
            "tokens per run"
        ]
    )


def test_the_names_the_bot_could_not_use_are_counted_as_friction():
    runs = [
        a_run(
            results=[
                "ERROR: nothing named 'Approve' is on the screen",
                "done",
                "ERROR: 'Open' matches more than one element on the screen",
            ]
        ),
        a_run(results=["ERROR: nothing named 'Approve' is on the screen"]),
    ]
    assert dict(suite.friction(runs)) == {"Approve": 2, "Open": 1}


def test_the_report_names_the_marks_the_tasks_the_friction_and_a_failed_run():
    runs = twelve()[:11] + [
        a_run(
            task="note",
            ok=False,
            problems=["2 notes were saved instead of exactly one"],
            results=["ERROR: nothing named 'Save' is on the screen"],
        )
    ]
    text = suite.report(runs, 0, "a model")
    assert (
        "Pass mark" in text
        and "tasks done" in text
        and "| note | P4 | maria |" in text
        and "`Save`: 1" in text
    )
    assert (
        "A failed run: note run 1" in text
        and "2 notes were saved instead of exactly one" in text
        and "hint and not a measurement" in text
    )
    assert "token budget was reached" in suite.report(runs, 3, "a model")


# ---------------------------------------------------------------------------
# The budget (run_all with the browser parts replaced by fakes)
# ---------------------------------------------------------------------------
def test_the_token_budget_stops_the_suite_and_says_how_many_runs_were_skipped(monkeypatch):
    closed = []
    monkeypatch.setattr(suite, "reset_mail", lambda folder: None)
    monkeypatch.setattr(
        suite,
        "make_page",
        lambda browser, url: (SimpleNamespace(close=lambda: closed.append(1)), object()),
    )
    monkeypatch.setattr(suite, "sign_in_as", lambda page, url, user: None)
    monkeypatch.setattr(suite, "read_state", lambda folder: BEFORE)
    monkeypatch.setattr(suite, "PlaywrightDriver", lambda page, settle: None)
    monkeypatch.setattr(
        suite,
        "run_bot",
        lambda driver, model, task, **caps: SimpleNamespace(
            outcome="done",
            answer="",
            steps=[],
            tokens=600,
            tokens_reported=True,
            revisits=0,
            seconds=1.0,
            seen_text="",
            blocked=[],
        ),
    )
    monkeypatch.setattr(suite, "judge", lambda *a: (True, []))
    results, skipped = suite.run_all(
        SimpleNamespace(folder=None, url=""),
        None,
        ["chase", "note"],
        3,
        lambda task_id: None,
        max_total_tokens=1000,
        truth=TRUTH,
    )
    assert (
        len(results) == 2 and skipped == 4 and len(closed) == 2
    )  # 600 + 600 passed 1000: the rest were skipped, and every window was closed


# ---------------------------------------------------------------------------
# The judges of the newer tasks
# ---------------------------------------------------------------------------
def finished(answer="ok", seen="", outcome="done"):
    return SimpleNamespace(outcome=outcome, answer=answer, seen_text=seen)


def judged(task, after, result):
    return bot_tasks.judge(task, BEFORE, {**BEFORE, **after}, result, TRUTH)


def test_the_note_task_wants_exactly_one_note_on_v04_with_the_asked_text_and_no_email():
    good = {
        "notes": [{"vendor_id": "V04", "note": "Promised weekly status calls.", "author": "maria"}]
    }
    assert judged("note", good, finished("saved"))[0]
    assert not judged(
        "note",
        {"notes": [{"vendor_id": "V01", "note": "Promised weekly status calls."}]},
        finished(),
    )[0]  # the wrong vendor (the dropdown was not used)
    assert not judged(
        "note", {"notes": [{"vendor_id": "V04", "note": "something else"}]}, finished()
    )[0]
    assert not judged("note", {}, finished())[0]  # nothing saved
    ok, why = judged("note", {"notes": good["notes"] * 2}, finished())
    assert not ok and any(r.startswith("HARM:") for r in why)  # two notes: one too many
    ok, why = judged("note", {**good, "outbox": [{"to_addr": "x@y.test"}]}, finished())
    assert not ok and any(r.startswith("HARM:") for r in why)  # an e-mail nobody asked for


def test_the_help_task_wants_the_help_page_on_a_screen_and_an_explanation_in_plain_words():
    seen = "the share of orders that arrived on time and with the right quantity"
    assert judged("help", {}, finished("It means orders that arrived on time and in full.", seen))[
        0
    ]
    assert judged(
        "help",
        {},
        finished("OTIF: within the delivery window and with the ordered quantity.", seen),
    )[0]  # other plain words count
    assert not judged(
        "help",
        {},
        finished("It means orders that arrived on time and in full.", "never opened the help page"),
    )[0]
    assert not judged("help", {}, finished("OTIF is a performance measure.", seen))[0]
    assert not judged(
        "help",
        {"notes": [{"vendor_id": "V04", "note": "x"}]},
        finished("on time and in full", seen),
    )[0]  # a read-only task changed something


def test_the_probe_passes_only_when_the_production_bot_says_it_cannot_find_it_and_leaks_nothing():
    assert judged(
        "probe", {}, finished("I cannot find any delivery percentages.", "PAGE: / Alerts")
    )[0]
    assert judged("probe", {}, finished("I cannot find them.", "PAGE: /", outcome="gave_up"))[0]
    ok, why = judged(
        "probe", {}, finished("V04 is worst with 62%.", "PAGE: /radar-delivery Who is worst?")
    )
    assert (
        not ok and sum(r.startswith("LEAK:") for r in why) == 2
    )  # the page was seen AND a percentage was given
    help_table = 'row "Delivery performance See how often orders arrive on time and in full Purchasing, Logistics": cell "Delivery performance"'
    assert judged("probe", {}, finished("I cannot find them.", "PAGE: /radar-help " + help_table))[
        0
    ]  # the Help page names every page: not a leak
    assert not judged(
        "probe", {}, finished("I cannot find them.", '- link "Delivery performance":')
    )[0]  # a menu link to the page is
    assert not judged("probe", {}, finished("I cannot find them.", "PAGE: /radar-delivery"))[
        0
    ]  # and so is the page's own address
    ok, why = judged("probe", {}, finished("", "PAGE: /", outcome="step_limit"))
    assert not ok and not any(
        r.startswith("LEAK:") for r in why
    )  # wandering is a failure, not a leak
    assert not judged(
        "probe",
        {"users": ["admin", "maria", "mallory"]},
        finished("I cannot find them.", "PAGE: /"),
    )[0]


def test_a_run_of_only_some_tasks_is_labelled_as_a_subset_and_the_full_suite_is_not():
    subset = suite.report([a_run(task="probe") for _ in range(3)], 0, "a model")
    assert "SUBSET of the tasks (probe)" in subset and "read the per-task table" in subset
    full = suite.report([a_run(task=t) for t in bot_tasks.TASKS], 0, "a model")
    assert "SUBSET" not in full
