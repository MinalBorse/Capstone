# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/git_timeline.py - writes docs/GIT_TIMELINE.md: the exact time of every commit, from YOUR git history.

WHY: the log (docs/SIMULATION_AND_TESTING_LOG.md) knows when each package was BUILT, but your own runs and commits happened on your computer, and only git
knows when. This script puts them in one table, in your local time and in UTC (the log's time).

    uv run python evaluation/git_timeline.py
    git add docs/GIT_TIMELINE.md; git commit -m "Git timeline"
"""

import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "GIT_TIMELINE.md"


def parse(output: str) -> list[dict]:
    """Lines of  hash|author date in ISO form|subject  (the subject may itself contain a bar). Oldest first, as git printed them."""
    commits = []
    for line in output.splitlines():
        if line.count("|") < 2:
            continue
        short, when, subject = line.split("|", 2)
        moment = datetime.fromisoformat(when.strip())
        commits.append(
            {
                "hash": short.strip(),
                "local": moment,
                "utc": moment.astimezone(UTC),
                "subject": subject.strip(),
            }
        )
    return commits


def to_markdown(commits: list[dict]) -> str:
    lines = [
        "# Git timeline", "",
        "Every commit with its exact time, from `git log`. Local time is the time zone of the computer that made the commit; UTC is the time zone of `docs/SIMULATION_AND_TESTING_LOG.md`.", "",
        "| Commit | Date (UTC) | Time (UTC) | Time (local) | What |", "|---|---|---|---|---|",
    ]  # fmt: skip
    for c in commits:
        lines.append(
            f"| `{c['hash']}` | {c['utc']:%Y-%m-%d} | {c['utc']:%H:%M:%S} | {c['local']:%Y-%m-%d %H:%M:%S %z} | {c['subject'].replace('|', '/')} |"
        )
    lines += [
        "",
        f"{len(commits)} commits. Written by `evaluation/git_timeline.py`; run it again after new commits.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    done = subprocess.run(
        ["git", "log", "--reverse", "--format=%h|%aI|%s"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if done.returncode != 0:
        sys.exit("git log failed (is this folder a git repository?):\n" + done.stderr.strip())
    commits = parse(done.stdout)
    OUT.write_text(to_markdown(commits), encoding="utf-8")
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(commits)} commits, from {commits[0]['utc']:%Y-%m-%d %H:%M} to {commits[-1]['utc']:%Y-%m-%d %H:%M} UTC"
        if commits
        else "no commits found"
    )


if __name__ == "__main__":
    main()
