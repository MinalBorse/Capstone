# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
tests/browser/conftest.py - the box the browser journeys run in. These tests drive the REAL app in a REAL browser.

HOW IT STAYS SAFE (the same rules every browser bot will follow)
    * A THROWAWAY COPY of the project is made for the run. Your real data folder is never opened.
    * The copy contains NO .env FILE (no real keys, no real passwords): the fixture refuses to start if one is found.
    * The app listens on 127.0.0.1 only, and the browser may load pages from that one address and nothing else.
    * E-mail stays a DRY RUN (the outbox table): every SMTP, tracing and real-key setting is removed from the app's environment.
    * Accounts are throwaway ones with fixed test passwords, created inside the copy.
    * The tests judge the app's SAVED STATE (outbox, notes, audit log, users) after the clicks, not what is on the screen.

THEY ARE OFF BY DEFAULT. Turn them on with   $env:RADAR_BROWSER_TESTS = "1"   and, once:
    uv add --dev playwright     then     uv run playwright install chromium
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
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


@pytest.fixture(scope="session")
def app_server(tmp_path_factory):
    """Copy the project, create the accounts and the alerts, start the real app, and hand back where it lives."""
    if os.getenv("RADAR_BROWSER_TESTS") != "1":
        pytest.skip(
            'Browser journeys are off. Turn them on with  $env:RADAR_BROWSER_TESTS = "1"  (see tests/browser/conftest.py).'
        )
    folder = tmp_path_factory.mktemp("box") / "project"
    shutil.copytree(ROOT, folder, ignore=shutil.ignore_patterns(*NEVER_COPY))
    assert not (folder / ".env").exists(), "the throwaway copy must never hold the real .env file"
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
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    log = open(folder / "server.log", "w", encoding="utf-8")  # noqa: SIM115  (closed when the run ends)
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "streamlit_app.py", "--server.port", str(port), "--server.address", "127.0.0.1", "--server.headless", "true", "--browser.gatherUsageStats", "false"],
        cwd=folder, env=clean_environment(), stdout=log, stderr=subprocess.STDOUT,
    )  # fmt: skip
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            if urllib.request.urlopen(f"{url}/_stcore/health", timeout=2).read().strip() == b"ok":
                break
        except Exception:  # noqa: BLE001  not up yet
            time.sleep(1)
    else:
        server.kill()
        pytest.fail(
            "the app did not start:\n"
            + (folder / "server.log").read_text(encoding="utf-8", errors="replace")[-800:]
        )
    yield {"url": url, "folder": folder}
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
    log.close()


@pytest.fixture
def state(app_server):
    """A function that reads what the app SAVED (outbox, notes, audit, users). The judge never trusts the screen."""

    def read() -> dict:
        done = run_in_copy(app_server["folder"], STATE)
        assert done.returncode == 0, done.stderr[-800:]
        return json.loads(done.stdout.strip().splitlines()[-1])

    return read


@pytest.fixture(scope="session")
def browser():
    pytest.importorskip("playwright.sync_api", reason="uv add --dev playwright")
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        chromium = pw.chromium.launch()
    except Exception as error:  # noqa: BLE001
        pw.stop()
        pytest.skip(
            f"No browser installed. Run:  uv run playwright install chromium   ({str(error)[:80]})"
        )
    yield chromium
    chromium.close()
    pw.stop()


@pytest.fixture
def new_page(browser, app_server):
    """A function that opens a fresh browser window that may only reach the app on 127.0.0.1."""
    opened = []

    def make():
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.set_default_timeout(60000)
        page = context.new_page()
        page.blocked, page.errors = [], []
        base = app_server["url"]

        def only_the_app(route):
            if route.request.url.startswith((base, "data:", "blob:", "about:")):
                route.continue_()
            else:
                page.blocked.append(route.request.url)
                route.abort()

        context.route("**/*", only_the_app)
        page.on("pageerror", lambda error: page.errors.append(str(error)))
        opened.append(context)
        return page

    yield make
    for context in opened:
        context.close()
