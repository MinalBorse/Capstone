# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The chaos bots' own machinery, tested without a browser: how a problem is recognised, the marks (each can fail alone), the report, and the
two patches the safe box can apply to its THROWAWAY copy (a slow mail server, and a removed send lock, used only to prove the bot catches the bug).
"""

import ast
from pathlib import Path

import pytest

from evaluation import bot_box
from evaluation import run_chaos as chaos
from evaluation.simulation_targets import CHAOS

STORE = Path(bot_box.ROOT, "radar", "store.py")


def outcome(name="double_click", problems=(), findings=()):
    return {
        "name": name,
        "what": "x",
        "ok": not problems,
        "problems": list(problems),
        "findings": list(findings),
        "seconds": 1.0,
    }


def ten(**change):
    return [outcome(name) for name in list(chaos.SCENARIOS)[:-1]] + [
        outcome(list(chaos.SCENARIOS)[-1], **change)
    ]


def verdicts(outcomes):
    return {name: ok for name, ok, _ in chaos.check_marks(chaos.summarise(outcomes))}


def test_the_ten_scenarios_each_have_a_function_and_a_plain_description():
    assert len(chaos.SCENARIOS) == 10
    for name, (function, what) in chaos.SCENARIOS.items():
        assert callable(function) and len(what) > 15, name
    assert {
        "double_click",
        "two_tabs_same_draft",
        "two_users_at_once",
        "phone_screen",
        "odd_inputs",
    } <= set(chaos.SCENARIOS)


def test_the_log_reader_says_what_failed_and_ignores_noise():
    log = "INFO started\nTraceback (most recent call last):\n  File x.py, line 3\n    boom()\nConnectionResetError: [WinError 10054] reset\nWARNING a font was blocked\nValueError: bad Exception: boom"
    found = chaos.server_trouble(log)
    assert len(found) == 2
    assert (
        "ConnectionResetError" in found[0] and "File x.py" in found[0]
    )  # the exception and the last frame, not just the word Traceback
    assert "Exception: boom" in found[1]
    assert (
        chaos.server_trouble("INFO started\nWARNING nothing\nYou can now view your Streamlit app")
        == []
    )
    assert chaos.log_excerpt(log)[0] == "INFO started" and "ConnectionResetError" in " ".join(
        chaos.log_excerpt(log)
    )
    assert chaos.log_excerpt("nothing wrong here") == []


def test_clean_scenarios_pass_every_mark_and_each_kind_of_problem_fails_its_own_mark():
    assert all(verdicts(ten()).values())
    assert verdicts(ten(problems=["DUPLICATE: 2 e-mails"]))["no duplicate sends"] is False
    assert (
        verdicts(ten(problems=["ERROR SCREEN: the red error box is showing"]))["no error screens"]
        is False
    )
    assert verdicts(ten(problems=["SERVER: Traceback"]))["no server problems"] is False
    assert verdicts(ten(problems=["BROWSER: the page reported"]))["no browser errors"] is False
    assert verdicts(ten(problems=["CRASH: TimeoutError"]))["no scenario crashed"] is False
    assert (
        verdicts([outcome() for _ in range(3)])["enough scenarios"] is False
    )  # a subset is labelled as one


def test_the_report_lists_problems_findings_and_says_a_clean_run_is_not_a_proof():
    text = chaos.report(
        ten(problems=["DUPLICATE: 2 e-mails in round 1"], findings=["e-mails per round: [2]"])
    )
    assert (
        "Pass mark" in text and "Problems in" in text and "DUPLICATE: 2 e-mails in round 1" in text
    )
    assert (
        "Findings (not failures)" in text
        and "e-mails per round: [2]" in text
        and "clean run is not a proof" in text
    )


def test_the_marks_were_written_before_the_first_chaos_run_and_demand_zero_duplicates():
    text = Path(chaos.__file__).with_name("simulation_targets.py").read_text(encoding="utf-8")
    assert (
        "BEFORE the first chaos run" in text
        and CHAOS["max_duplicate_sends"] == 0
        and CHAOS["max_error_screens"] == 0
    )


def test_the_slow_mail_patch_and_the_removed_lock_patch_are_valid_python_and_say_what_they_do():
    source = STORE.read_text(encoding="utf-8")
    slow = bot_box.slow_mail_code(0.8)
    ast.parse(source + slow)
    assert "_slow_clock.sleep(0.8)" in slow and "send_email" in slow
    broken = bot_box.without_send_lock(source)
    ast.parse(broken)
    assert (
        "THE SEND LOCK IS REMOVED" in broken and "THE SEND LOCK IS REMOVED" not in source
    )  # the real store is never changed
    with pytest.raises(ValueError):
        bot_box.without_send_lock(
            "def other(): pass"
        )  # if the store changes shape, the proof fails loudly


WINDOWS_RESET = (
    "Exception in callback _ProactorBasePipeTransport._call_connection_lost(None)\n"
    "Traceback (most recent call last):\n"
    '  File "C:\\Python\\Lib\\asyncio\\events.py", line 84, in _run\n    self._context.run(self._callback, *self._args)\n'
    '  File "C:\\Python\\Lib\\asyncio\\proactor_events.py", line 165, in _call_connection_lost\n    self._sock.shutdown(socket.SHUT_RDWR)\n'
    "ConnectionResetError: [WinError 10054] An existing connection was forcibly closed by the remote host\n"
)  # fmt: skip


def test_a_windows_connection_reset_raised_only_inside_asyncio_is_noise_not_a_server_problem():
    """AMENDED after the author's second Windows run: this was the one remaining server problem, and it was noise from a browser closing a window."""
    assert chaos.server_trouble(WINDOWS_RESET) == []
    assert chaos.harmless_disconnects(WINDOWS_RESET) == 1
    assert chaos.harmless_disconnects(WINDOWS_RESET + WINDOWS_RESET) == 2


def test_the_same_reset_is_still_a_problem_when_any_frame_belongs_to_the_app_or_another_library():
    app_frame = WINDOWS_RESET.replace(
        "    self._sock.shutdown(socket.SHUT_RDWR)\n",
        '  File "C:\\project\\radar\\store.py", line 99, in send_email\n    smtp.send()\n',
    )
    assert len(chaos.server_trouble(app_frame)) == 1 and chaos.harmless_disconnects(app_frame) == 0
    library = WINDOWS_RESET.replace(
        "asyncio", "tornado"
    )  # the same reset, but the frames are in another library
    assert library != WINDOWS_RESET and "asyncio" not in library.split("Traceback")[1]
    assert (
        chaos.server_trouble(library) != []
    )  # not asyncio: stays a problem (the rule is deliberately narrow)
    other = WINDOWS_RESET.replace(
        "ConnectionResetError: [WinError 10054] An existing connection was forcibly closed by the remote host",
        "ValueError: something else",
    )
    assert (
        len(chaos.server_trouble(other)) == 1
    )  # a different exception inside asyncio is a problem too


def test_a_harmless_disconnect_is_reported_as_a_finding_in_the_scenario_result(tmp_path):
    from types import SimpleNamespace

    (tmp_path / "server.log").write_text("INFO started\n", encoding="utf-8")
    box = SimpleNamespace(folder=tmp_path)

    def noisy(box_, browser):
        (box_.folder / "server.log").write_text("INFO started\n" + WINDOWS_RESET, encoding="utf-8")
        return [], ["scenario finding"]

    chaos.SCENARIOS["__noisy"] = (noisy, "a scenario used only by this test")
    try:
        (outcome,) = chaos.run_scenarios(box, None, ["__noisy"])
    finally:
        del chaos.SCENARIOS["__noisy"]
    assert outcome["ok"] and outcome["problems"] == []
    assert (
        any("harmless connection-reset" in f for f in outcome["findings"])
        and "scenario finding" in outcome["findings"]
    )
