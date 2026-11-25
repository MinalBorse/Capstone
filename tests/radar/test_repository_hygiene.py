# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
What must never be committed: a real key, a person's user name inside a path, private data, a backup copy. Found by the author's secret check on 2026-11-25:
the chaos report had copied a Windows path with the user name into files that are committed.
"""

import re
from pathlib import Path

from evaluation import run_chaos
from evaluation.scrub_paths import files_to_look_at, has_personal_path, scrub

ROOT = Path(__file__).resolve().parents[2]
# Shapes of REAL keys (an OpenRouter key is sk-or-v1- plus 64 hex characters; a LangSmith key is lsv2_pt_ or lsv2_sk_ plus letters and digits; an AWS key id is AKIA plus 16).
REAL_KEY = re.compile(
    r"sk-or-v1-[0-9a-f]{20,}|lsv2_(?:pt|sk)_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{32,}"
)
SKIP_DIRS = {
    ".venv",
    ".git",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "site-packages",
}


def test_the_scrubber_hides_the_user_name_in_windows_unix_and_mac_paths_and_in_json():
    windows = 'File "C:\\Users\\Jane_Doe\\AppData\\Roaming\\uv\\python\\Lib\\asyncio\\proactor_events.py", line 165'
    assert "Jane_Doe" not in scrub(windows) and "C:\\Users\\<user>\\AppData" in scrub(windows)
    escaped = '"last frame": "File \\"C:\\\\Users\\\\Jane_Doe\\\\AppData\\\\Roaming\\\\x.py\\""'  # the same path inside a JSON file: doubled backslashes
    assert "Jane_Doe" not in scrub(escaped) and "C:\\\\Users\\\\<user>\\\\AppData" in scrub(escaped)
    assert (
        scrub("/home/jane/project/x.py") == "/home/<user>/project/x.py"
        and scrub("/Users/jane/project/x.py") == "/Users/<user>/project/x.py"
    )
    for text in (windows, escaped, "/home/jane/x", "/Users/jane/x"):
        assert scrub(scrub(text)) == scrub(text)  # running it twice changes nothing more
    assert (
        scrub("D:\\AI app\\CapstoneRadar\\evaluation") == "D:\\AI app\\CapstoneRadar\\evaluation"
    )  # a project folder that is not under Users is left alone
    assert has_personal_path(windows) and not has_personal_path(scrub(windows))


def test_the_chaos_report_does_not_copy_the_users_name_from_a_traceback():
    log = (
        "Traceback (most recent call last):\n"
        '  File "C:\\Users\\Jane_Doe\\AppData\\Roaming\\uv\\python\\Lib\\asyncio\\proactor_events.py", line 165, in _call_connection_lost\n'
        "    self._sock.shutdown()\n"
        "ValueError: something unexpected\n"
    )
    problems, excerpt = run_chaos.server_trouble(log), run_chaos.log_excerpt(log)
    assert problems and "Jane_Doe" not in " ".join(problems) and "<user>" in " ".join(problems)
    assert excerpt and "Jane_Doe" not in " ".join(excerpt)


def test_no_saved_result_or_document_contains_a_personal_path():
    """If this fails, run   uv run python evaluation/scrub_paths.py   once (it rewrites the files) and commit the result."""
    dirty = [
        str(p.relative_to(ROOT))
        for p in files_to_look_at()
        if has_personal_path(p.read_text(encoding="utf-8", errors="replace"))
    ]
    assert dirty == [], f"personal paths in: {dirty}. Run  uv run python evaluation/scrub_paths.py"


def test_no_file_in_the_project_holds_a_real_looking_key():
    found = []
    for path in ROOT.rglob("*"):
        if (
            not path.is_file()
            or SKIP_DIRS & set(path.parts)
            or path.suffix in {".duckdb", ".db", ".png", ".zip", ".pyc", ".sqlite"}
            or path.name == ".env"
            or path.stat().st_size > 3_000_000
        ):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if REAL_KEY.search(text):
            found.append(str(path.relative_to(ROOT)))
    assert found == [], f"a real-looking key is in: {found}. Revoke the key first, then remove it."


def test_the_key_pattern_catches_real_shapes_and_ignores_placeholders_and_test_values():
    assert REAL_KEY.search("OPENROUTER_API_KEY=sk-or-v1-" + "a1b2c3d4" * 8)
    assert REAL_KEY.search("LANGSMITH_API_KEY=lsv2_pt_" + "abcDEF1234" * 3)
    assert (
        not REAL_KEY.search("OPENROUTER_API_KEY=sk-or-v1-...")
        and not REAL_KEY.search("sk-or-test")
        and not REAL_KEY.search("sk-or-real-key")
        and not REAL_KEY.search("lsv2_...")
    )


def test_the_gitignore_keeps_secrets_private_data_and_backup_copies_out_of_the_repository():
    rules = {
        line.strip()
        for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert {".env", "data/*.db", "data/*.duckdb", "*.bak", ".venv/"} <= rules
    assert "seed_mini" not in (ROOT / ".gitignore").read_text(
        encoding="utf-8"
    )  # the comment used to point at a script that no longer exists
