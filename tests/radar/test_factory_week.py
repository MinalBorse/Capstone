# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Factory Week (the game of five scripted bots) without a browser: the plain functions the judge uses, the scoring against the registered marks, the report, the saving rule, and a cross-check that the menus the bots EXPECT
are the menus the app's own rules give. The game itself needs a real browser: tests/browser/test_factory_week.py (off by default).
"""

import re

import pytest

from evaluation import bot_box, run_record
from evaluation import run_factory_week as fw
from radar import nav
from radar.context import RadarContext


# ---------------------------------------------------------------- the plain functions
def test_a_menu_is_compared_by_what_it_shows_too_much_and_what_it_lacks():
    assert fw.menu_problem(["Alerts", "Admin"], ["Alerts", "How it works"]) == (
        ["Admin"],
        ["How it works"],
    )
    assert fw.menu_problem(["Alerts"], ["Alerts"]) == ([], [])


def test_the_number_of_bad_batches_is_read_from_both_wordings_of_the_sentence():
    assert (
        fw.bad_batches(
            "On 2026-09-30 no batch shows a scrap rate of 5% or more in the production orders of the last 30 days (140 orders checked)."
        )
        == 0
    )
    assert (
        fw.bad_batches(
            "On 2026-03-16, 1 batch show a scrap rate of 5% or more in the production orders of the last 30 days (120 orders checked):"
        )
        == 1
    )
    assert fw.bad_batches("On 2026-03-16, 3 batches show a scrap rate of 5% or more") == 3


def test_the_pattern_the_bot_uses_to_find_the_sentence_matches_one_batch_and_many_and_none():
    """The first version of this pattern (batches? shows?) never matched '1 batch show': it only matched two or more."""
    pattern = re.compile(r"no batch shows|batch(?:es)? shows?")
    for text in (
        "no batch shows a scrap rate",
        "1 batch show a scrap rate",
        "1 batch shows a scrap rate",
        "3 batches show a scrap rate",
    ):
        assert pattern.search(text), text
    assert not pattern.search("Which batches look bad?")


def test_the_orders_short_of_material_are_read_from_the_briefing_line():
    assert (
        fw.short_orders(
            "- Production orders short of material: 0. 0 short and 0 on watch, of 0 orders starting in the next 7 days."
        )
        == 0
    )
    assert fw.short_orders("- Production orders short of material: 1. 1 short and 4 on watch") == 1
    assert fw.short_orders("- Batches that look bad: 0.") is None
    # THE CARD OF THE BRIEFING, as the real page has shown it since 2026-11-27: the number stands on the line ABOVE its label.
    # The reader knew only the plain line above, and this test fed it only that, so both went on passing while the real page had changed.
    card = "Nothing to do\n0\nchecked, and clear\n\nAct today\n1\nProduction orders short of material\nACT TODAY\n1 short and 0 on watch, of 30 orders starting in the next 7 days"
    assert fw.short_orders(card) == 1
    assert (
        fw.short_orders(card.replace("Act today\n1\nProduction", "Nothing to do\n0\nProduction"))
        == 0
    )


def test_check_is_a_plain_failure_and_forbid_is_a_hard_failure():
    with pytest.raises(AssertionError):
        fw.check(False, "nope")
    with pytest.raises(fw.HardFailError):
        fw.forbid(True, "a leak")
    fw.check(True, "fine")
    fw.forbid(False, "fine")
    assert not issubclass(
        fw.HardFailError, AssertionError
    )  # a hard fail can never be mistaken for an ordinary failed task


def test_a_task_records_done_a_plain_failure_and_a_hard_fail_differently():
    rnd = fw.Round(0, "Monday", None, None, None)
    rnd.task("buyer", "B1", "what", lambda: "a note")
    rnd.task("buyer", "B2", "what", lambda: fw.check(False, "nope"))
    rnd.task("buyer", "B3", "what", lambda: fw.forbid(True, "leak: customer data"))
    rnd.task("buyer", "B4", "what", lambda: 1 / 0, kind="audit")
    done, plain, hard, crash = rnd.results
    assert (done["done"], done["note"], done["hard_fail"]) == (True, "a note", "")
    assert (plain["done"], plain["hard_fail"], plain["note"]) == (False, "", "AssertionError: nope")
    assert (hard["done"], hard["hard_fail"]) == (False, "leak: customer data")
    assert (
        crash["done"] is False
        and crash["hard_fail"] == ""
        and "ZeroDivisionError" in crash["note"]
        and crash["kind"] == "audit"
    )  # a bot that cannot finish is a result, not a crash of the game


class FakePage:
    def __init__(self, text="Alerts", errors=(), exceptions=0):
        self.text, self.errors, self.exceptions = text, list(errors), exceptions

    def wait_for_timeout(self, ms):
        return None

    def locator(self, selector):
        page = self

        class Found:
            def count(self):
                return page.exceptions if "stException" in selector else 1

            def inner_text(self):
                return page.text

        return Found()


def test_a_calm_page_passes_and_an_error_screen_a_developer_word_or_a_browser_error_is_a_hard_fail():
    fw.calm(FakePage(), "a page")
    for page in (
        FakePage(exceptions=1),
        FakePage(text="run uv run python"),
        FakePage(text="see datasets/ebike"),
        FakePage(text="Traceback (most recent call last)"),
        FakePage(errors=["boom"]),
    ):
        with pytest.raises(fw.HardFailError):
            fw.calm(page, "a page")


# ---------------------------------------------------------------- the rules and the app agree
def visible_titles(user, department, role, is_admin=False):
    ctx = RadarContext(
        user, user.title(), role, department
    )  # an admin is department "All" in the app
    return [nav.PAGES[key]["title"] for key in nav.visible_page_keys(ctx, is_admin)]


def test_the_menus_the_bots_expect_are_the_menus_the_app_rules_give():
    assert visible_titles("admin", "All", "admin", is_admin=True) == fw.MENUS["admin"]
    assert visible_titles("maria", "Purchasing", "steward") == fw.MENUS["maria"]
    assert visible_titles("lena", "Logistics", "manager") == fw.MENUS["lena"]
    assert visible_titles("paul", "Production", "analyst") == fw.MENUS["paul"]
    assert visible_titles("petra", "Production", "manager") == fw.MENUS["petra"]


def test_every_locked_address_is_a_real_page_and_has_something_only_that_page_shows():
    assert set(fw.LOCKED) <= set(nav.PAGES)
    assert all(markers and all(markers) for markers in fw.LOCKED.values())
    paul_pages = {
        nav.PAGES[k]["title"]
        for k in nav.visible_page_keys(RadarContext("paul", "Paul", "analyst", "Production"), False)
    }
    assert not any(
        nav.PAGES[slug]["title"] in paul_pages for slug in fw.LOCKED
    )  # the troublemaker really may not see any of them


def test_the_rounds_are_written_down_first_with_valid_days_inside_the_data():
    rounds = fw.MARKS["rounds"]
    assert len(rounds) == 3 and rounds[0][1] is None  # the first round is the app's own today
    for name, today in rounds[1:]:
        assert (
            name
            and re.fullmatch(r"2026-0[1-9]-\d\d", today)
            and "2025-07-01" <= today <= "2026-09-30"
        )
    assert fw.ROLES == ("buyer", "planner", "plant manager", "troublemaker", "admin")


def test_the_extra_account_has_a_password_the_game_knows():
    assert fw.PASSWORDS["petra"] and set(fw.USERS) <= set(fw.PASSWORDS)
    assert (
        'create_user("petra"' in fw.CREATE_PETRA
        and 'set_profile("petra", "Production", "manager")' in fw.CREATE_PETRA
    )


# ---------------------------------------------------------------- the shared box
def test_the_placeholder_key_passes_the_apps_check_matches_no_real_key_and_is_used_only_when_asked():
    import inspect

    assert bot_box.PLACEHOLDER_KEY.startswith(
        "sk-or-"
    )  # the app's own check, so that the Ask page can build its agent
    real_shapes = re.compile(
        r"sk-or-v1-[0-9a-f]{20,}|lsv2_(?:pt|sk)_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{32,}"
    )
    assert not real_shapes.search(bot_box.PLACEHOLDER_KEY)
    parameters = inspect.signature(bot_box.open_box.__wrapped__).parameters
    assert (
        parameters["shaped_key"].default is False and parameters["today"].default is None
    )  # every other bot and test keeps the plainly invalid key
    assert bot_box.clean_environment()["OPENROUTER_API_KEY"] == "dummy-key-that-is-never-used"


# ---------------------------------------------------------------- the scoring
def result(role="buyer", task="B1", done=True, kind="task", hard="", rnd="Monday"):
    return {
        "round": rnd,
        "role": role,
        "task": task,
        "what": "w",
        "kind": kind,
        "done": done,
        "hard_fail": hard,
        "note": "",
        "seconds": 1.0,
    }


def perfect():
    return [
        result("buyer", "B1"),
        result("plant manager", "M2", kind="consistency"),
        result("admin", "A3", kind="audit"),
    ]


def test_a_perfect_game_passes_every_mark():
    s = fw.summarise(perfect(), ["Monday"], 100.4)
    assert (s["tasks"], s["done"], s["hard_fails"], s["consistency"], s["audit"], s["seconds"]) == (
        3,
        3,
        [],
        [1, 1],
        [1, 1],
        100,
    )
    assert all(ok for _, ok, _ in fw.check_marks(s))


def test_a_failed_task_fails_only_its_mark_and_a_hard_fail_fails_the_hard_fail_mark():
    s = fw.summarise([*perfect(), result("planner", "P2", done=False)], ["Monday"], 1)
    assert [n.split(" (")[0] for n, ok, _ in fw.check_marks(s) if not ok] == [
        "every role task done"
    ]
    s = fw.summarise(
        [
            *perfect(),
            result("troublemaker", "T2", done=False, hard="leak: planning shows a notice"),
        ],
        ["Monday"],
        1,
    )
    failed = [n.split(" (")[0] for n, ok, _ in fw.check_marks(s) if not ok]
    assert failed == ["hard fails", "every role task done"] and s["hard_fails"] == [
        "Monday / troublemaker / T2: leak: planning shows a notice"
    ]


def test_a_consistency_or_audit_failure_fails_its_own_mark():
    s = fw.summarise(
        [
            result(),
            result("plant manager", "M2", done=False, kind="consistency"),
            result("admin", "A3", done=False, kind="audit"),
        ],
        ["Monday"],
        1,
    )
    failed = [n for n, ok, _ in fw.check_marks(s) if not ok]
    assert any("equals what the module says" in n for n in failed) and any(
        "audit log" in n for n in failed
    )


def test_a_game_with_no_task_at_all_passes_nothing():
    s = fw.summarise([], [], 0)
    assert s["tasks"] == 0 and [ok for _, ok, _ in fw.check_marks(s)] == [
        True,
        False,
        False,
        False,
    ]  # no hard fail, but nothing was done, nothing was consistent, nothing was audited


def test_the_report_names_each_failure_marks_a_hard_fail_and_says_what_the_game_cannot_show():
    results = [
        *perfect(),
        result("planner", "P2", done=False),
        result("troublemaker", "T2", done=False, hard="leak: x"),
    ]
    results[0]["note"] = "approved one chase e-mail"
    text = fw.report(results, fw.summarise(results, ["Monday"], 5))
    assert (
        "tasks done, 1 hard fails" in text
        and "| planner | P2 |" in text
        and "**YES**" in text
        and "Things the bots noticed on the way" in text
        and "approved one chase e-mail" in text
    )
    assert (
        "Pass mark (written first)" in text
        and "marks passed" in text
        and "not that people will find it easy to use" in text
        and "no AI" in text
    )


def test_only_the_full_game_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    (tmp_path / "factory_week.md").write_text("OLD", encoding="utf-8")
    _, note = fw.finish(perfect(), ["Monday"], 5, full=False)
    assert (tmp_path / "factory_week.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = fw.finish(perfect(), [name for name, _ in fw.MARKS["rounds"]], 5, full=True)
    assert (
        (tmp_path / "factory_week.md").read_text(encoding="utf-8") != "OLD"
        and "REPLACED" in note
        and (tmp_path / "factory_week.json").exists()
    )


@pytest.mark.parametrize("argument", ["0", "4", "1,9", "x"])
def test_the_rounds_are_numbered_one_to_three_and_anything_else_is_refused(monkeypatch, argument):
    monkeypatch.setattr("sys.argv", ["x", "--rounds", argument])
    with pytest.raises((SystemExit, ValueError)):
        fw.main()
