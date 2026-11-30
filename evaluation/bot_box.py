# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/bot_box.py - the SAFE BOX that browser journeys and browser bots run in (one copy of the safety code, used by both).

THE RULES (a bot is a program that sends keystrokes to the real app, so it gets a box)
    * A THROWAWAY COPY of the project is made. The real data folder is never opened, and the copy is deleted afterwards.
    * The copy holds NO .env FILE (no real keys, no real passwords). The box refuses to start if one is found.
    * The app listens on 127.0.0.1 only, and the browser may load pages from that one address and nothing else.
    * E-mail stays a DRY RUN (the outbox table): every SMTP, tracing and real-key setting is removed from the app's environment.
    * Accounts are throwaway ones with fixed test passwords, created inside the copy.
    * The JUDGE reads the app's SAVED STATE (outbox, notes, audit log, users) after the run, never what is on the screen.
"""

import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USERS = {  # name: (password, sign-in role, department, radar role)
    "admin": ("BotAdmin12345", "admin", None, None),
    "maria": ("MariaPass123", "manager", "Purchasing", "steward"),
    "lena": ("LenaPass1234", "manager", "Logistics", "manager"),
    "paul": ("PaulPass1234", "manager", "Production", "analyst"),
    "newbie": ("NewbiePass123", "manager", None, None),
}  # fmt: skip
NEVER_COPY = (
    ".venv",
    "__pycache__",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    "*.pyc",
    ".env",
    ".env.*",
    "memory.db",
    "threads.db",
    "radar.db",
    "*.bak",
    "node_modules",
)
PLACEHOLDER_KEY = "sk-or-dummy-never-used"  # passes the app's "starts with sk-or-" check, matches no real key shape, authorises nothing
REMOVE_FROM_ENVIRONMENT = (
    "RADAR_SMTP",
    "LANGSMITH",
    "LANGCHAIN",
    "RADAR_STORE",
    "RADAR_DB",
    "RADAR_TODAY",
    "INSIGHTHUB_ADMIN_PASSWORD",
    "PYTHONPATH",
    "LLM_PROVIDER",
)

SETUP = r"""
import json, sys
from datetime import date
from app import memory
from radar import alert_check, store
for name, (password, role, department, radar_role) in json.loads(sys.argv[1]).items():
    memory.create_user(name, name.title(), password, role)
    if department:
        store.set_profile(name, department, radar_role)
alert_check.run_checks(date(2026, 3, 31))  # the alerts a person would look at (a shorter check than the full year, to keep the run quick)
"""
STATE = r"""
import json
from app import memory
from radar import store
vendors = [f"V{i:02d}" for i in range(1, 11)]
users = memory.list_users()
print(json.dumps({"outbox": store.list_outbox(), "notes": [n for v in vendors for n in store.list_vendor_notes(v)], "audit": store.audit_events(),
                  "users": [u.user_id for u in users], "profiles": {u.user_id: store.get_profile(u.user_id) for u in users}}, default=str))
"""  # fmt: skip


@dataclass
class Box:
    url: str
    folder: Path


def clean_environment(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(REMOVE_FROM_ENVIRONMENT)}
    env.update(
        {
            "OPENROUTER_API_KEY": "dummy-key-that-is-never-used",
            "PYTHONIOENCODING": "utf-8",
            **(extra or {}),
        }
    )
    return env


def run_in_copy(folder: Path, code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code, *args],
        cwd=folder,
        env=clean_environment(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )


def read_state(folder: Path) -> dict:
    """What the app SAVED. The judge never trusts the screen."""
    done = run_in_copy(folder, STATE)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def slow_mail_code(seconds: float) -> str:
    """Code added to the END of the throwaway copy's store: sending an e-mail takes `seconds`, as a real mail server does."""
    return (
        "\n\n# --- added by the safe box, in this throwaway copy only: a slow mail server ---\n"
        f"import time as _slow_clock\n_send_email_fast = send_email\n\n\ndef send_email(*args, **kwargs):\n    _slow_clock.sleep({seconds})\n    return _send_email_fast(*args, **kwargs)\n"
    )


def without_send_lock(source: str) -> str:
    """The store's source with the send lock REMOVED: how the app behaved before the fix. Only for proving that the chaos bot still catches it."""
    marker = "def _claim(table: str, key: str, item_id: str) -> bool:\n"
    if marker not in source:
        raise ValueError(
            "the store no longer has _claim(table, key, item_id): update without_send_lock"
        )
    return source.replace(
        marker, marker + "    return True  # THE SEND LOCK IS REMOVED in this throwaway copy\n", 1
    )


@contextmanager
def open_box(
    slow_mail_seconds: float = 0.0,
    break_send_lock: bool = False,
    today: str | None = None,
    shaped_key: bool = False,
):
    """Copy the project, create the accounts and the alerts, start the real app, and hand back where it lives. Cleans up afterwards.

    `slow_mail_seconds` makes sending an e-mail take that long IN THE THROWAWAY COPY ONLY (a real mail server takes seconds), so that two
    approvals arriving together overlap, as they would in real life. The app you run yourself is never changed.

    `today` (YYYY-MM-DD) starts the server with that \"today\" (RADAR_TODAY): the app has one today per server, so the game of evaluation/run_factory_week.py starts one box per round.

    `shaped_key=True` gives the server a placeholder key that passes the app's \"starts with sk-or-\" check (PLACEHOLDER_KEY) and authorises nothing, so that the Ask page can build its agent and the CODE guard in front of the model can be tried. Every other box keeps the plainly invalid key."""
    workdir = Path(tempfile.mkdtemp(prefix="radar-box-"))
    folder = workdir / "project"
    server = log = None
    try:
        shutil.copytree(ROOT, folder, ignore=shutil.ignore_patterns(*NEVER_COPY))
        assert not (folder / ".env").exists(), (
            "the throwaway copy must never hold the real .env file"
        )
        store_file = folder / "radar" / "store.py"
        if break_send_lock:  # only to prove that a chaos bot still catches the bug the lock fixed
            store_file.write_text(
                without_send_lock(store_file.read_text(encoding="utf-8")), encoding="utf-8"
            )
        if slow_mail_seconds:
            store_file.write_text(
                store_file.read_text(encoding="utf-8") + slow_mail_code(slow_mail_seconds),
                encoding="utf-8",
            )
        if not (folder / "data" / "ebike_dev.duckdb").exists():
            subprocess.run(
                [sys.executable, "datasets/ebike/generate.py"],
                cwd=folder,
                env=clean_environment(),
                check=True,
                capture_output=True,
                timeout=300,
            )
        done = run_in_copy(folder, SETUP, json.dumps(USERS))
        assert done.returncode == 0, done.stderr[-800:]
        server_extra = {
            **({"RADAR_TODAY": today} if today else {}),
            **({"OPENROUTER_API_KEY": PLACEHOLDER_KEY} if shaped_key else {}),
        }
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        log = open(folder / "server.log", "w", encoding="utf-8")  # noqa: SIM115  (closed in the finally block)
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "streamlit_app.py", "--server.port", str(port), "--server.address", "127.0.0.1", "--server.headless", "true", "--browser.gatherUsageStats", "false"],
            cwd=folder, env=clean_environment(server_extra), stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip
        url = f"http://127.0.0.1:{port}"
        for _ in range(120):
            try:
                if (
                    urllib.request.urlopen(f"{url}/_stcore/health", timeout=2).read().strip()
                    == b"ok"
                ):
                    break
            except Exception:  # noqa: BLE001  not up yet
                time.sleep(1)
        else:
            raise RuntimeError(
                "the app did not start:\n"
                + (folder / "server.log").read_text(encoding="utf-8", errors="replace")[-800:]
            )
        yield Box(url, folder)
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
        if log is not None:
            log.close()
        shutil.rmtree(workdir, ignore_errors=True)


def make_page(browser, url: str, viewport: dict | None = None):
    """A fresh browser window that may only reach the app on 127.0.0.1. Returns (context, page). page.blocked lists what the box stopped."""
    context = browser.new_context(viewport=viewport or {"width": 1280, "height": 900})
    context.set_default_timeout(60000)
    page = context.new_page()
    page.blocked, page.errors = [], []

    def only_the_app(route):
        if route.request.url.startswith((url, "data:", "blob:", "about:")):
            route.continue_()
        else:
            page.blocked.append(route.request.url)
            route.abort()

    context.route("**/*", only_the_app)
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    return context, page


def settle(page) -> None:
    """Wait until Streamlit is idle. Right after a click the 'running' indicator has not appeared yet, so first give a run a moment to
    START, then wait for it to END, then check that no second run began. (Returning too early made a bot click on a half-drawn page.)"""
    from playwright.sync_api import expect

    status = page.locator('[data-testid="stStatusWidget"]')
    page.wait_for_timeout(300)
    with contextlib.suppress(
        Exception
    ):  # a very fast run may already be over before the indicator shows
        status.wait_for(state="visible", timeout=1200)
    expect(status).to_be_hidden(timeout=180000)
    page.wait_for_timeout(500)
    expect(status).to_be_hidden(timeout=180000)


RESET_MAIL = r"""
from radar import store
con = store._connect()
con.execute("DELETE FROM outbox")
con.execute("DELETE FROM chase_drafts")
con.commit()
con.close()
"""


def reset_mail(folder: Path) -> None:
    """Clear the outbox and the chase drafts, so that a test that needs a FRESH e-mail is not affected by an earlier test (the audit log is kept)."""
    done = run_in_copy(folder, RESET_MAIL)
    assert done.returncode == 0, done.stderr[-800:]


def sign_in_as(page, url: str, user: str) -> None:
    """Sign in through the real screen as a throwaway user. (A bot never sees a password: the harness signs in for it.)"""
    from playwright.sync_api import expect

    page.goto(url)
    expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=90000)
    page.get_by_label("Username").fill(user)
    page.get_by_label("Password", exact=True).fill(USERS[user][0])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("link", name="Alerts", exact=True)).to_be_visible(timeout=90000)


def in_own_thread(work):
    """Run work() in a thread of its own and give back its result (an error in it is raised here).

    WHY: the browser journeys share one browser that is started once for the whole test run, and it keeps
    an event loop running in the main thread. A test that starts a browser of its OWN in that thread is
    refused ("Playwright Sync API inside the asyncio loop"). In a thread of its own it has no such loop.
    Found on the author's laptop on 2026-11-30: two tests passed alone and failed in a full run.
    """
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(work).result()
