# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/scrub_paths.py - hide the PERSONAL part of file paths in the saved result files, so that sharing the repository does not share your user name.

WHY: a stack trace in a log contains the path of the Python files, for example  C:\\Users\\<your name>\\AppData\\Roaming\\uv\\python\\...  The chaos report
copied such lines into evaluation/results/chaos.md and chaos.json, which are committed. A user name is a small thing, but it is yours and it does not need
to be public.

    uv run python evaluation/scrub_paths.py --check     lists the files that contain a personal path (changes nothing)
    uv run python evaluation/scrub_paths.py             rewrites them:  C:\\Users\\<your name>\\...  becomes  C:\\Users\\<user>\\...

The chaos runner now scrubs what it writes, so this is for what was saved earlier. Git history keeps the old text: see docs/SECURITY_ASSESSMENT.md.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = (
    "evaluation/results",
    "docs",
    "README.md",
    "CHANGELOG.md",
)  # where saved results and documents live
PERSONAL = [  # (what to find, what to keep). The separators may be doubled in a JSON file: C:\\Users\\name
    (re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)(?!<user>)[^\\/\s\"'`|<>]+"), r"\1<user>"),
    (re.compile(r"(/home/)(?!<user>)[^/\s\"'`|<>]+"), r"\1<user>"),
    (re.compile(r"(/Users/)(?!<user>)[^/\s\"'`|<>]+"), r"\1<user>"),
]


def scrub(text: str) -> str:
    """The same text with the user name in every personal path replaced by <user>. Running it twice changes nothing more."""
    for pattern, keep in PERSONAL:
        text = pattern.sub(keep, text)
    return text


def has_personal_path(text: str) -> bool:
    return scrub(text) != text


def files_to_look_at() -> list[Path]:
    found = []
    for target in TARGETS:
        path = ROOT / target
        found += (
            [path]
            if path.is_file()
            else sorted(
                p
                for p in path.rglob("*")
                if p.is_file() and p.suffix in (".md", ".json", ".txt", ".csv")
            )
        )
    return [p for p in found if "archive" not in p.parts]


def main() -> None:
    check = "--check" in sys.argv
    dirty = []
    for path in files_to_look_at():
        text = path.read_text(encoding="utf-8", errors="replace")
        if has_personal_path(text):
            dirty.append(path)
            if not check:
                path.write_text(scrub(text), encoding="utf-8")
    verb = "contain" if check else "contained (and now do not)"
    print(
        f"{len(dirty)} file(s) {verb} a personal path."
        + "".join(f"\n  {p.relative_to(ROOT)}" for p in dirty)
    )
    if check and dirty:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
