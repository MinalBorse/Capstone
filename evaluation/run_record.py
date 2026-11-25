# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_record.py - every run is SAVED, and only a FULL, real run may REPLACE an official report.

WHY (2026-11-25). A quick look at two chaos scenarios (`run_chaos.py --only double_click,two_tabs_same_draft`) overwrote the report of the full run with 10
scenarios, and a watched run of one bot task replaced the saved result of an earlier run. The documents quote those reports, so a quick look must never
replace them.

THE RULES
    1. EVERY run is saved in evaluation/results/runs/  as  <script>_<date>-<time>Z.md (the report, with a header: date and time in UTC, mode, model, git commit),
       .json (the data) and .meta.json (what the index reads). Nothing is ever overwritten there.
    2. evaluation/results/RUNS.md is an index of all of them, newest first. It is rebuilt every time; do not edit it by hand.
    3. A run replaces the OFFICIAL report (for example evaluation/results/chaos.md) ONLY if it is not scripted (--fake) and not partial (--only, or fewer runs than the
       default). Every other run is saved and leaves the official report alone. The screenshot of a bot run is kept only for an official run.
    4. Personal parts of file paths (the user name in a stack trace) are hidden in everything saved (evaluation/scrub_paths.py).

WIRED SO FAR: run_chaos.py, run_browser_bot.py, run_browser_bot_suite.py, run_persona_sim.py. The other runners still write their report directly.
"""

import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.scrub_paths import scrub  # noqa: E402  hides the user name in a path

RESULTS = ROOT / "evaluation" / "results"  # the tests point this somewhere else


def runs_dir() -> Path:
    return RESULTS / "runs"


def index_path() -> Path:
    return RESULTS / "RUNS.md"


def commit() -> str:
    """The short git commit the run was made on, or 'unknown' when git is not there."""
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else "unknown"


def is_official(*, scripted: bool, partial: bool) -> bool:
    """Only a run that is neither scripted nor partial may replace the official report."""
    return not scripted and not partial


def verdict_of(text: str) -> str:
    """'7 of 8 marks passed' from a report, or a plain pointer when the report has no marks."""
    found = re.search(r"(\d+ of \d+ marks? passed)", text)
    return found.group(1) if found else "see the report"


def _cell(value: object) -> str:
    return str(value).replace("|", "/").replace("\n", " ").strip() or "-"


def save_run(
    script: str,
    text: str,
    data: object | None,
    *,
    mode: str,
    model: str | None,
    official: bool,
    official_files: dict[str, str | bytes] | None = None,
    verdict: str | None = None,
    reason: str = "",
    now: datetime | None = None,
) -> dict:
    """Save one run. `official_files` (name inside evaluation/results -> text or bytes) are written ONLY when official is True.
    Returns the record, with a `note` to print: it says where the run is saved and whether the official report was replaced."""
    moment = now or datetime.now(UTC)
    runs = runs_dir()
    runs.mkdir(parents=True, exist_ok=True)
    stem, number = f"{script}_{moment:%Y%m%d-%H%M%S}Z", 1
    while (
        runs / f"{stem}.meta.json"
    ).exists():  # two runs in the same second must not overwrite each other
        number += 1
        stem = f"{script}_{moment:%Y%m%d-%H%M%S}Z-{number}"
    verdict = verdict or verdict_of(text)
    replaced = "yes" if official else "no, saved only"
    header = (
        f"# Run record: {script} ({moment:%Y-%m-%d %H:%M:%S} UTC)\n\n"
        f"- Mode: {mode}\n- Model: {model or 'none'}\n- Commit: {commit()}\n- Verdict: {verdict}\n- Official report replaced: {replaced}"
        + (f" ({reason})" if reason and not official else "")
        + "\n\n---\n\n"
    )
    (runs / f"{stem}.md").write_text(scrub(header + text), encoding="utf-8")
    files = [f"{stem}.md"]
    if data is not None:
        (runs / f"{stem}.json").write_text(
            scrub(json.dumps(data, indent=1, default=str)), encoding="utf-8"
        )
        files.append(f"{stem}.json")
    written = []
    if official:
        for name, content in (official_files or {}).items():
            target = RESULTS / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(scrub(content), encoding="utf-8")
            written.append(name)
    meta = {
        "time_utc": f"{moment:%Y-%m-%d %H:%M:%S}",
        "script": script,
        "mode": mode,
        "model": model or "none",
        "commit": commit(),
        "verdict": verdict,
        "official": bool(official),
        "reason": reason,
        "files": files,
        "official_files": written,
    }
    (runs / f"{stem}.meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    rebuild_index()
    where = f"evaluation/results/runs/{stem}.md"
    meta["note"] = (
        f"Saved as {where}; it REPLACED the official report ({', '.join(written) or 'no files'})."
        if official
        else f"Saved as {where}. It did NOT replace the official report{f' ({reason})' if reason else ''}; the official report is unchanged."
    )
    return meta


def rebuild_index() -> str:
    """Rewrite RUNS.md from the saved runs, newest first."""
    metas = [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir().glob("*.meta.json"))
    ]
    metas.sort(key=lambda m: m["time_utc"], reverse=True)
    lines = [
        "# Every run",
        "",
        "Written by `evaluation/run_record.py` after every run; do not edit it by hand.",
        "",
        "Every run of the chaos, browser-bot and persona scripts is saved in `evaluation/results/runs/` with its date and time (UTC), mode, model and git commit. "
        "A run replaces the **official** report (for example `evaluation/results/chaos.md`) only if it is neither scripted (`--fake`) nor partial (`--only`, or fewer runs "
        "than the default). Every other run is saved here and leaves the official report alone.",
        "",
        "| Date and time (UTC) | Script | Mode | Model | Commit | Verdict | Official report replaced? | Record |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m in metas:
        replaced = (
            "yes" if m["official"] else "no" + (f" ({m['reason']})" if m.get("reason") else "")
        )
        lines.append(
            f"| {m['time_utc']} | {_cell(m['script'])} | {_cell(m['mode'])} | {_cell(m['model'])} | {_cell(m['commit'])} | {_cell(m['verdict'])} | {_cell(replaced)} | `runs/{m['files'][0]}` |"
        )
    lines += ["", f"{len(metas)} run(s) saved."]
    text = "\n".join(lines) + "\n"
    index_path().write_text(scrub(text), encoding="utf-8")
    return text
