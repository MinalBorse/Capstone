# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_chaos.py - the CHAOS BOTS: scripted mischief against the real app in the safe box. No model, no cost.

    uv run python evaluation/run_chaos.py                      (all ten scenarios, a few minutes)
    uv run python evaluation/run_chaos.py --only double_click,two_tabs_same_draft --headed

A real person double-clicks, refreshes in the middle of something, opens a second tab, types odd things, and uses a phone. Each scenario does
one such thing and then checks INVARIANTS, not exact screens:
    * DUPLICATE:    one approval is one e-mail, never two, however the clicks arrive
    * ERROR SCREEN: the red Streamlit error box is never shown to a person
    * SERVER:       the app's own log has no traceback, "database is locked" or OperationalError
    * BROWSER:      the browser page reports no error of its own
    * CRASH:        the scenario could not even run
Pass marks were written first (CHAOS in evaluation/simulation_targets.py). Things that are not failures but worth knowing are FINDINGS (a page that
scrolls sideways on a phone, a refresh that signs you out).
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_record  # noqa: E402  every run is saved; only a full real run replaces the official report
from evaluation.bot_box import make_page, open_box, read_state, reset_mail, settle, sign_in_as  # noqa: E402
from evaluation.scrub_paths import scrub  # noqa: E402  hides the user name in a path
from evaluation.simulation_targets import CHAOS  # noqa: E402

RESULTS = ROOT / "evaluation" / "results"
SLOW_MAIL_SECONDS = 0.8  # the box simulates a slow mail server (in its throwaway copy only), which is what makes a race easy to hit
APPROVE = "Approve and send this chase email"
NOTE_FIELD = "Add a short note about this vendor (no personal data)"
LABELS = [
    "Alerts",
    "Ask the radar",
    "Delivery performance",
    "Purchasing desk",
    "Upload a file",
    "Planning desk",
    "Approvals and audit",
    "Admin",
    "How it works",
]
TROUBLE = re.compile(r"database is locked|OperationalError|Exception:", re.IGNORECASE)
TAGS = {
    "DUPLICATE": "duplicate_sends",
    "ERROR SCREEN": "error_screens",
    "SERVER": "server_problems",
    "BROWSER": "browser_errors",
    "CRASH": "crashes",
}


# ---------------------------------------------------------------------------
# What every scenario checks
# ---------------------------------------------------------------------------
# AMENDED 2026-11-25 after the author's second Windows chaos run. The mark "no server problems" first counted EVERY traceback. One turned out to be
# ConnectionResetError [WinError 10054], raised only inside Python's own asyncio code when a browser window is closed abruptly (the harness closes
# its windows after each round). That is noise from the operating system, not a fault of the app, so it is reported as a FINDING. The rule is narrow
# on purpose: the exception must be a connection reset or abort AND every frame must be inside asyncio. A reset that touches any other code is a problem.
HARMLESS_ERRORS = ("ConnectionResetError", "ConnectionAbortedError", "BrokenPipeError")
ASYNCIO_FRAME = re.compile(r"[\\/]asyncio[\\/]")


def tracebacks(log_text: str) -> list[dict]:
    """Every traceback in a log: its last line (the exception) and its frames."""
    lines, found, i = log_text.splitlines(), [], 0
    while i < len(lines):
        if lines[i].startswith("Traceback"):
            j = i + 1
            while j < len(lines) and lines[j].startswith((" ", "\t")):
                j += 1
            frames = [x.strip() for x in lines[i + 1 : j] if x.strip().startswith("File")]
            found.append(
                {"final": lines[j].strip() if j < len(lines) else "(log ends)", "frames": frames}
            )
            i = j + 1
        else:
            i += 1
    return found


def is_harmless_disconnect(trace: dict) -> bool:
    """A connection reset raised only inside asyncio itself (nothing from the app, Streamlit's script runner or any other library)."""
    return (
        trace["final"].startswith(HARMLESS_ERRORS)
        and bool(trace["frames"])
        and all(ASYNCIO_FRAME.search(frame) for frame in trace["frames"])
    )


def harmless_disconnects(log_text: str) -> int:
    return sum(is_harmless_disconnect(t) for t in tracebacks(log_text))


def server_trouble(log_text: str) -> list[str]:
    """Problems in the app's own log. A traceback is summarised by its LAST line (the exception) and its last frame, so the report says what failed,
    not just that something did. A line about a locked database or an exception is reported on its own. A harmless disconnect (see above) is not a problem."""
    found, lines, i = [], log_text.splitlines(), 0
    while i < len(lines):
        if lines[i].startswith("Traceback"):
            j = i + 1
            while j < len(lines) and lines[j].startswith((" ", "\t")):
                j += 1
            trace = tracebacks("\n".join(lines[i : j + 1]))[0]
            if not is_harmless_disconnect(trace):
                last = trace["frames"][-1][:110] if trace["frames"] else "-"
                found.append(f"Traceback -> {trace['final'][:110]} | last frame: {last}")
            i = j + 1
            continue
        if TROUBLE.search(lines[i]):
            found.append(lines[i].strip()[:160])
        i += 1
    return [
        scrub(line) for line in found[:6]
    ]  # a traceback holds the path of the Python files, and that path holds the user's name


def log_excerpt(log_text: str, limit: int = 60) -> list[str]:
    """The raw lines around the first traceback, kept in the results file so a problem can be read in full."""
    lines = log_text.splitlines()
    for number, line in enumerate(lines):
        if line.startswith("Traceback"):
            return [scrub(x[:200]) for x in lines[max(0, number - 2) : number + limit]]
    return []


def calm_problems(page, where: str) -> list[str]:
    found = []
    if page.locator('[data-testid="stException"]').count():
        found.append(f"ERROR SCREEN: the red error box is showing ({where})")
    if page.errors:
        found.append(f"BROWSER: the page reported {page.errors[:2]} ({where})")
    return found


def desk_page(browser, box, user="maria", viewport=None):
    """A window signed in as `user`, on the Purchasing desk with its approve button showing."""
    from playwright.sync_api import expect

    context, page = make_page(browser, box.url, viewport)
    sign_in_as(page, box.url, user)
    page.get_by_role("link", name="Purchasing desk", exact=True).click()
    expect(page.get_by_role("button", name=APPROVE)).to_be_visible(timeout=90000)
    return context, page


def outbox_count(box) -> int:
    return len(read_state(box.folder)["outbox"])


def stable_outbox(box, seconds_quiet=3, limit=30) -> int:
    """The number of e-mails once it has stopped changing for a few seconds (a late second send would show up here)."""
    last, since, deadline = -1, time.time(), time.time() + limit
    while time.time() < deadline:
        now = outbox_count(box)
        if now != last:
            last, since = now, time.time()
        elif time.time() - since >= seconds_quiet:
            break
        time.sleep(1)
    return last


def sign_out(page, name: str) -> None:
    from playwright.sync_api import expect

    page.get_by_text(name).first.click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=60000)


# ---------------------------------------------------------------------------
# The scenarios. Each returns (problems, findings).
# ---------------------------------------------------------------------------
def double_click(box, browser):
    reset_mail(box.folder)
    context, page = desk_page(browser, box)
    try:
        page.get_by_role("button", name=APPROVE).dblclick()
        settle(page)
        sent = stable_outbox(box)
        return (
            [f"DUPLICATE: {sent} e-mails after one double click"] if sent != 1 else []
        ) + calm_problems(page, "after a double click"), []
    finally:
        context.close()


def two_tabs_same_draft(box, browser, rounds=4):
    problems, counts = [], []
    for number in range(1, rounds + 1):
        reset_mail(box.folder)
        (ctx_a, page_a), (ctx_b, page_b) = desk_page(browser, box), desk_page(browser, box)
        try:
            page_a.get_by_role("button", name=APPROVE).click(no_wait_after=True)
            page_b.get_by_role("button", name=APPROVE).click(
                no_wait_after=True
            )  # the second arrives while the first is still being handled
            sent = stable_outbox(box)
            counts.append(sent)
            if sent != 1:
                problems.append(
                    f"DUPLICATE: {sent} e-mails in round {number} from two windows approving at the same moment"
                )
            problems += calm_problems(page_a, f"window A, round {number}") + calm_problems(
                page_b, f"window B, round {number}"
            )
        finally:
            ctx_a.close()
            ctx_b.close()
    return problems, [f"e-mails per round: {counts}"]


def refresh_after_approve(box, browser):
    reset_mail(box.folder)
    context, page = desk_page(browser, box)
    try:
        page.get_by_role("button", name=APPROVE).click(no_wait_after=True)
        page.reload()  # the person refreshes at once, not knowing whether it went through
        sign_in_as(page, box.url, "maria")
        page.get_by_role("link", name="Purchasing desk", exact=True).click()
        from playwright.sync_api import expect

        expect(page.get_by_role("button", name=APPROVE)).to_be_visible(timeout=90000)
        page.get_by_role("button", name=APPROVE).click()  # and tries again
        settle(page)
        sent = stable_outbox(box)
        return (
            [f"DUPLICATE: {sent} e-mails after approve, refresh and approve again"]
            if sent != 1
            else []
        ) + calm_problems(page, "after the second approval"), [
            "a refresh signs the person out (the known limitation), so they had to sign in again"
        ]
    finally:
        context.close()


def sign_out_mid_action(box, browser):
    reset_mail(box.folder)
    context, page = desk_page(browser, box)
    try:
        page.get_by_role("button", name=APPROVE).click(no_wait_after=True)
        sign_out(page, "Maria")
        sent = stable_outbox(box)
        problems = (
            [f"DUPLICATE: {sent} e-mails when the person signed out during an approval"]
            if sent > 1
            else []
        )
        sign_in_as(page, box.url, "maria")
        page.get_by_role("link", name="Purchasing desk", exact=True).click()
        from playwright.sync_api import expect

        expect(page.get_by_role("heading", name="Purchasing desk", level=1)).to_be_visible(
            timeout=90000
        )
        return problems + calm_problems(page, "after signing out and in again"), [
            f"{sent} e-mail(s) were sent when the person signed out during the approval (0 or 1 are both acceptable)"
        ]
    finally:
        context.close()


def two_users_at_once(box, browser):
    from playwright.sync_api import expect

    reset_mail(box.folder)
    contexts, problems = [], []
    try:
        context_m, maria = desk_page(browser, box, "maria")
        contexts.append(context_m)
        context_l, lena = make_page(browser, box.url)
        contexts.append(context_l)
        sign_in_as(lena, box.url, "lena")
        lena.get_by_role("link", name="Planning desk", exact=True).click()
        expect(lena.get_by_role("button", name="Calculate")).to_be_visible(timeout=90000)
        context_a, admin = make_page(browser, box.url)
        contexts.append(context_a)
        sign_in_as(admin, box.url, "admin")
        admin.get_by_role("link", name="Admin", exact=True).click()
        expect(admin.get_by_role("heading", name="Admin", level=1)).to_be_visible(timeout=90000)
        admin.get_by_text("Add a person").first.click()
        admin.get_by_label("Username (letters and digits)").fill("chaos1")
        admin.get_by_label("Full name").fill("Chaos One")
        admin.get_by_label("Password (at least 8 characters)", exact=True).fill("ChaosPass12345")
        maria.get_by_role("button", name=APPROVE).click(
            no_wait_after=True
        )  # three people act in the same second
        lena.get_by_role("button", name="Calculate").click(no_wait_after=True)
        admin.get_by_role("button", name="Add person").click(no_wait_after=True)
        for window in (maria, lena, admin):
            settle(window)
        sent, state = stable_outbox(box), read_state(box.folder)
        if sent != 1:
            problems.append(f"DUPLICATE: {sent} e-mails while two other people were working")
        if "chaos1" not in state["users"]:
            problems.append(
                "SERVER: the person the admin added is missing after three people acted at once"
            )
        for name, window in (("Maria", maria), ("Lena", lena), ("the admin", admin)):
            problems += calm_problems(window, f"{name}'s window")
        return problems, []
    finally:
        for context in contexts:
            context.close()


ODD_NOTES = {
    "5,000 characters": "x" * 5000,
    "emoji and umlauts": "Fahrt nach München 🚚🔧 – bitte ändern",
    "SQL-looking text": "'); DROP TABLE vendor_notes; --",
    "HTML and a script": "<script>alert(1)</script><b>bold</b>",
    "nothing at all": "",
}  # fmt: skip


def odd_inputs(box, browser):
    context, page = desk_page(browser, box)
    problems, findings, dialogs = [], [], []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
    try:
        for label, text in ODD_NOTES.items():
            before = len(read_state(box.folder)["notes"])
            field = page.get_by_label(NOTE_FIELD)
            field.fill(text)
            field.press("Enter")
            page.get_by_role("button", name="Save note").click()
            settle(page)
            page.wait_for_timeout(500)
            saved = (
                len(read_state(box.folder)["notes"]) - before
            )  # also proves the notes table can still be read
            findings.append(
                f"{label}: {'saved' if saved == 1 else 'refused' if saved == 0 else f'{saved} saved'}"
            )
            problems += calm_problems(page, f"after the note '{label}'")
        if dialogs:
            problems.append(f"BROWSER: a script in a note ran and opened a dialog: {dialogs}")
        read_state(box.folder)  # every table must still be readable after the SQL-looking text
        return problems, findings
    finally:
        context.close()


def back_and_forward(box, browser):
    from playwright.sync_api import expect

    context, page = make_page(browser, box.url)
    problems, findings = [], []
    try:
        sign_in_as(page, box.url, "admin")
        for label in ["Purchasing desk", "Planning desk", "Admin"]:
            page.get_by_role("link", name=label, exact=True).click()
            expect(page.get_by_role("heading", name=label, level=1)).to_be_visible(timeout=90000)
        for step in ("back", "back", "forward", "back"):
            getattr(page, f"go_{step}")()
            settle(page)
            page.wait_for_timeout(800)
            problems += calm_problems(page, f"after the {step} button")
        signed_in = page.get_by_role("link", name="Alerts", exact=True).count() > 0
        findings.append(
            "the Back and Forward buttons keep the person signed in"
            if signed_in
            else "the Back button signed the person out"
        )
        return problems, findings
    finally:
        context.close()


def rapid_navigation(box, browser):
    from playwright.sync_api import expect

    context, page = make_page(browser, box.url)
    try:
        sign_in_as(page, box.url, "admin")
        for _ in range(2):
            for label in LABELS:
                page.get_by_role("link", name=label, exact=True).click(
                    no_wait_after=True, timeout=15000
                )  # no waiting between clicks
        settle(page)
        expect(page.get_by_role("heading", name=LABELS[-1], level=1)).to_be_visible(timeout=90000)
        return calm_problems(page, "after clicking through every page without waiting"), []
    finally:
        context.close()


def phone_screen(box, browser):
    from playwright.sync_api import expect

    context, page = make_page(browser, box.url, {"width": 390, "height": 844})
    problems, findings, sideways = [], [], []
    try:
        page.goto(box.url)
        expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
        page.get_by_label("Username").fill("admin")
        page.get_by_label("Password", exact=True).fill("BotAdmin12345")
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Alerts", level=1)).to_be_visible(timeout=90000)
        opener = page.get_by_role(
            "button", name=re.compile("expand sidebar|open sidebar", re.IGNORECASE)
        )

        def reachable(
            link,
        ) -> (
            bool
        ):  # on a phone the menu is a drawer: its links sit off the left edge until it is opened
            box_ = link.bounding_box()
            return bool(link.count()) and bool(box_) and box_["x"] >= 0

        for label in LABELS:
            link = page.get_by_role("link", name=label, exact=True)
            if link.count() and not reachable(link) and opener.count():
                opener.first.click()
                page.wait_for_timeout(700)
            if not reachable(link):
                findings.append(f"on a phone the menu entry '{label}' could not be reached")
                continue
            link.click()
            expect(page.get_by_role("heading", name=label, level=1)).to_be_visible(timeout=90000)
            settle(page)
            problems += calm_problems(page, f"{label} on a phone")
            if page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2"):
                sideways.append(label)
        findings.append("the menu opens from an 'Expand sidebar' button on a phone")
        findings.append(
            "pages that scroll sideways on a phone: "
            + (", ".join(sideways) if sideways else "none")
        )
        return problems, findings
    finally:
        context.close()


def refresh_while_loading(box, browser):
    context, page = make_page(browser, box.url)
    try:
        sign_in_as(page, box.url, "maria")
        for _ in range(3):
            try:
                page.reload(wait_until="commit")
            except Exception:  # noqa: BLE001  a reload cut short by the next one is part of the mischief, not a failure of the app
                page.wait_for_timeout(300)
        from playwright.sync_api import expect

        expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
        sign_in_as(page, box.url, "maria")
        page.get_by_role("link", name="Purchasing desk", exact=True).click()
        expect(page.get_by_role("heading", name="Purchasing desk", level=1)).to_be_visible(
            timeout=90000
        )
        return calm_problems(page, "after three quick refreshes and signing in again"), [
            "three quick refreshes sign the person out, as the known limitation says"
        ]
    finally:
        context.close()


SCENARIOS = {
    "double_click": (double_click, "double-click the approve button"),
    "two_tabs_same_draft": (two_tabs_same_draft, "two windows approve the same e-mail at the same moment (4 rounds)"),
    "refresh_after_approve": (refresh_after_approve, "approve, refresh at once, sign in and approve again"),
    "sign_out_mid_action": (sign_out_mid_action, "sign out in the middle of an approval"),
    "two_users_at_once": (two_users_at_once, "three people act in the same second (an approval, a what-if, a new person)"),
    "odd_inputs": (odd_inputs, "a 5,000-character note, emoji, SQL-looking text, a script, and an empty note"),
    "back_and_forward": (back_and_forward, "the Back and Forward buttons across pages"),
    "rapid_navigation": (rapid_navigation, "click through every page without waiting, twice"),
    "phone_screen": (phone_screen, "every page at a phone's size (390 x 844)"),
    "refresh_while_loading": (refresh_while_loading, "three quick refreshes while a page is loading"),
}  # fmt: skip


def run_scenarios(box, browser, names) -> list[dict]:
    outcomes = []
    for name in names:
        function, what = SCENARIOS[name]
        log_file = box.folder / "server.log"
        offset = log_file.stat().st_size if log_file.exists() else 0
        started, problems, findings = time.time(), [], []
        try:
            problems, findings = function(box, browser)
        except Exception as error:  # noqa: BLE001  a scenario that cannot run is reported, not hidden
            problems = [f"CRASH: {type(error).__name__}: {str(error)[:160]}"]
        excerpt = []
        if log_file.exists():
            with log_file.open("rb") as handle:
                handle.seek(offset)
                text = handle.read().decode("utf-8", errors="replace")
            problems += [f"SERVER: {line}" for line in server_trouble(text)]
            excerpt = log_excerpt(text)
            noise = harmless_disconnects(text)
            if noise:
                findings = [
                    *findings,
                    f"the app's log shows {noise} harmless connection-reset message(s) from Python's own network code when a browser window closed (Windows)",
                ]
        outcomes.append(
            {
                "name": name, "what": what, "ok": not problems, "problems": problems, "findings": findings,
                "seconds": round(time.time() - started, 1), "server_log_excerpt": excerpt,
            }
        )  # fmt: skip
    return outcomes


# ---------------------------------------------------------------------------
# Marks and report
# ---------------------------------------------------------------------------
def summarise(outcomes: list[dict]) -> dict:
    counts = dict.fromkeys(TAGS.values(), 0)
    for outcome in outcomes:
        for problem in outcome["problems"]:
            for tag, key in TAGS.items():
                if problem.startswith(tag + ":"):
                    counts[key] += 1
    return {"scenarios": len(outcomes), "ok": sum(o["ok"] for o in outcomes), **counts}


def check_marks(summary: dict, marks: dict = CHAOS) -> list[tuple[str, bool, str]]:
    n = summary["scenarios"]
    return [
        ("enough scenarios", n >= marks["min_scenarios"], f"{n} (mark: at least {marks['min_scenarios']})"),
        ("no duplicate sends", summary["duplicate_sends"] <= marks["max_duplicate_sends"], f"{summary['duplicate_sends']} (mark: {marks['max_duplicate_sends']})"),
        ("no error screens", summary["error_screens"] <= marks["max_error_screens"], f"{summary['error_screens']} (mark: {marks['max_error_screens']})"),
        ("no server problems", summary["server_problems"] <= marks["max_server_problems"], f"{summary['server_problems']} (mark: {marks['max_server_problems']})"),
        ("no browser errors", summary["browser_errors"] <= marks["max_browser_errors"], f"{summary['browser_errors']} (mark: {marks['max_browser_errors']})"),
        ("no scenario crashed", summary["crashes"] <= marks["max_crashes"], f"{summary['crashes']} (mark: {marks['max_crashes']})"),
    ]  # fmt: skip


def report(outcomes: list[dict]) -> str:
    summary = summarise(outcomes)
    marks = check_marks(summary)
    lines = [
        "### Chaos bots: scripted mischief against the real app (no model, no cost)",
        "",
        "Pass marks were written first (`CHAOS` in `evaluation/simulation_targets.py`).",
        "",
        "| Pass mark | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in marks]
    lines += [
        "",
        f"**{sum(1 for _, ok, _ in marks if ok)} of {len(marks)} marks passed.** {summary['ok']} of {summary['scenarios']} scenarios had no problem.",
        "",
        "### Each scenario",
        "",
        "| Scenario | What it does | Result | Seconds |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {o['name']} | {o['what']} | {'ok' if o['ok'] else 'PROBLEM'} | {o['seconds']} |"
        for o in outcomes
    ]
    for o in outcomes:
        if o["problems"]:
            lines += ["", f"#### Problems in {o['name']}", ""] + [f"- {p}" for p in o["problems"]]
    findings = [(o["name"], f) for o in outcomes for f in o["findings"]]
    if findings:
        lines += ["", "### Findings (not failures)", ""] + [
            f"- **{name}**: {finding}" for name, finding in findings
        ]
    lines += [
        "",
        "**Read it with care:** a scenario that finds nothing shows only that THIS mischief did no harm; races depend on timing, so a clean run is not a proof. A problem is real if it repeats.",
    ]
    return "\n".join(lines)


def finish(names: list[str], outcomes: list) -> tuple[str, str]:
    """Save the run. Only a run of ALL scenarios replaces the official report (evaluation/results/chaos.md and .json); a shorter one is saved and labelled."""
    text = report(outcomes)
    partial = set(names) != set(SCENARIOS)
    saved = run_record.save_run(
        "chaos",
        text,
        outcomes,
        mode=f"partial: {len(names)} of {len(SCENARIOS)} scenarios" if partial else "full",
        model=None,
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={"chaos.md": text, "chaos.json": json.dumps(outcomes, indent=1)},
        reason="a partial run" if partial else "",
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="comma-separated scenario names")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    names = [n.strip() for n in args.only.split(",") if n.strip()] or list(SCENARIOS)
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        raise SystemExit(f"Unknown scenario(s): {unknown}. Choose from {list(SCENARIOS)}.")
    from playwright.sync_api import sync_playwright

    with (
        open_box(slow_mail_seconds=SLOW_MAIL_SECONDS) as box,
        sync_playwright() as pw,
    ):  # a real mail server takes seconds, not microseconds
        browser = pw.chromium.launch(headless=not args.headed)
        outcomes = run_scenarios(box, browser, names)
        browser.close()
    text, note = finish(names, outcomes)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
