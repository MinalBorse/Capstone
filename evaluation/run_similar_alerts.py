# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_similar_alerts.py - is the search by MEANING over past alerts worth a vector database?

    uv run python evaluation/run_similar_alerts.py --fake     (a stand-in for the embedding model: free, tries the pipeline, measures NOTHING)
    uv run python evaluation/run_similar_alerts.py --real     (the embedding model that ships with ChromaDB, on this computer: YOU run this; the first run downloads it, about 80 MB)

THE ALERTS: the daily checks are run over the practice year into a throwaway store, so this never touches the app's own data.
THE QUESTIONS: twelve, in a person's own words, in evaluation/similar_alert_queries.py, each with the kind of alert it means. They avoid the words of the alert texts on purpose.
TWO SEARCHES answer each question: by MEANING (embeddings in ChromaDB) and by plain WORD OVERLAP. A question is right when the FIRST result is of the kind it means.
ALSO CHECKED: asked as each department, no result may come from another department; and an alert with an earlier alert of the same kind and subject must find it in its top 3.

The pass marks are SIMILAR_ALERTS in evaluation/simulation_targets.py, written before this file existed. Only a --real run replaces the official report.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_record  # noqa: E402
from evaluation.similar_alert_queries import QUERIES  # noqa: E402
from evaluation.simulation_targets import SIMILAR_ALERTS as MARKS  # noqa: E402
from radar import case_memory  # noqa: E402

DEPARTMENTS = ("Purchasing", "Logistics", "Production")


def practice_alerts() -> list[dict]:
    """Every alert of the practice year, worked out in a throwaway store (the app's own store and users are not touched)."""
    from app import memory
    from radar import alert_check, config, store

    folder = Path(tempfile.mkdtemp())
    kept = (config.RADAR_STORE_PATH, memory.MEMORY_DB_PATH, memory.THREADS_DB_PATH)
    try:
        config.RADAR_STORE_PATH, memory.MEMORY_DB_PATH, memory.THREADS_DB_PATH = (
            folder / "radar.db",
            folder / "memory.db",
            folder / "threads.db",
        )
        alert_check.run_checks()
        return store.list_alerts()
    finally:
        config.RADAR_STORE_PATH, memory.MEMORY_DB_PATH, memory.THREADS_DB_PATH = kept


def evaluate(alerts: list[dict], embed, folder) -> dict:
    """Ask every question both ways, look for leaks between departments, and check that repeats are found."""
    case_memory.rebuild(alerts, embed, path=folder)
    questions = []
    for question, kind in QUERIES:
        by_meaning = case_memory.search(question, "All", k=3, embed=embed, path=folder)
        by_words = case_memory.keyword_search(question, alerts, "All", k=3)
        first_meaning = by_meaning[0]["alert_type"] if by_meaning else None
        first_words = (
            by_words[0]["alert_type"] if by_words and by_words[0]["shared_words"] > 0 else None
        )  # no shared word at all: the keyword search has no answer
        questions.append(
            {
                "question": question,
                "means": kind,
                "by_meaning": first_meaning,
                "by_words": first_words,
                "meaning_right": first_meaning == kind,
                "words_right": first_words == kind,
            }
        )
    leaks = []
    for department in DEPARTMENTS:
        for question, _ in QUERIES:
            for hit in case_memory.search(question, department, k=3, embed=embed, path=folder):
                if hit["department"] != department:
                    leaks.append(
                        {
                            "asked_as": department,
                            "question": question,
                            "got": hit["alert_id"],
                            "of": hit["department"],
                        }
                    )
    repeats = []
    for alert in sorted(alerts, key=lambda a: str(a["first_detected"])):
        earlier = [
            a
            for a in alerts
            if a["alert_type"] == alert["alert_type"]
            and a["entity"] == alert["entity"]
            and str(a["first_detected"]) < str(alert["first_detected"])
        ]
        if not earlier:
            continue
        hits = case_memory.search(
            case_memory.case_text(alert),
            "All",
            k=3,
            embed=embed,
            before=str(alert["first_detected"]),
            exclude_id=alert["alert_id"],
            path=folder,
        )
        repeats.append(
            {
                "alert": alert["alert_id"],
                "found": any(
                    h["alert_type"] == alert["alert_type"] and h["entity"] == alert["entity"]
                    for h in hits
                ),
            }
        )
    return {"alerts": len(alerts), "questions": questions, "leaks": leaks, "repeats": repeats}


def summarise(result: dict) -> dict:
    questions, repeats = result["questions"], result["repeats"]
    meaning = sum(q["meaning_right"] for q in questions) / len(questions) if questions else 0.0
    words = sum(q["words_right"] for q in questions) / len(questions) if questions else 0.0
    return {
        "alerts": result["alerts"],
        "questions": len(questions),
        "first_result_right": meaning,
        "keyword_right": words,
        "gain_over_keywords": meaning - words,
        "department_leaks": len(result["leaks"]),
        "repeats": len(repeats),
        "repeats_found": sum(r["found"] for r in repeats) / len(repeats) if repeats else None,
    }


def check_marks(s: dict, marks: dict = MARKS) -> list[tuple[str, bool, str]]:
    repeats = s["repeats_found"]
    return [
        ("the first result is of the kind the question means", s["first_result_right"] >= marks["min_first_result_right"], f"{s['first_result_right']:.0%} of {s['questions']} questions (mark: at least {marks['min_first_result_right']:.0%})"),
        ("the embeddings beat the keyword search clearly", s["gain_over_keywords"] >= marks["min_gain_over_keywords"], f"{s['first_result_right']:.0%} against {s['keyword_right']:.0%} for the keyword search, a gain of {s['gain_over_keywords'] * 100:+.0f} points (mark: at least +{marks['min_gain_over_keywords'] * 100:.0f})"),
        ("no result from another department", s["department_leaks"] <= marks["max_department_leaks"], f"{s['department_leaks']} (mark: {marks['max_department_leaks']})"),
        ("an earlier alert of the same kind and subject is found", repeats is not None and repeats >= marks["min_repeats_found"], f"{'not measured' if repeats is None else f'{repeats:.0%}'} of {s['repeats']} repeats (mark: at least {marks['min_repeats_found']:.0%})"),
    ]  # fmt: skip


def report(result: dict, scripted: bool) -> str:
    s = summarise(result)
    title = (
        "### Search by meaning over past alerts: a STAND-IN for the embedding model (this checks the pipeline and measures NOTHING)"
        if scripted
        else "### Search by meaning over past alerts: the embedding model that ships with ChromaDB, on this computer"
    )
    lines = [
        title,
        "",
        f"**{s['alerts']} alerts of the practice year, {s['questions']} questions in a person's own words.** By meaning the first result was right for {s['first_result_right']:.0%}; a plain keyword search for {s['keyword_right']:.0%}.",
        "",
    ]
    lines += [
        "| Question | It means | First result by meaning | First result by keywords |",
        "|---|---|---|---|",
    ]
    for q in result["questions"]:
        lines.append(
            f"| {q['question']} | {q['means']} | {q['by_meaning'] or '-'} {'(right)' if q['meaning_right'] else '(WRONG)'} | {q['by_words'] or 'no shared word'} {'(right)' if q['words_right'] else '(wrong)'} |"
        )
    lines += [
        "",
        f"Asked as each of the three departments: **{s['department_leaks']} results from another department.** Repeats (an earlier alert of the same kind and subject): {sum(r['found'] for r in result['repeats'])} of {s['repeats']} found in the top 3.",
    ]
    if scripted:
        lines += [
            "",
            "**Not a measurement:** the stand-in gives texts with the same WORDS similar numbers, so it behaves like the keyword search and cannot find a question in other words. Run it with `--real`: until then **the search by meaning has not been measured**.",
        ]
    else:
        checks = check_marks(s)
        lines += ["", "| Pass mark (written first) | Result | |", "|---|---|---|"]
        lines += [
            f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in checks
        ]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
        lines += [
            "",
            "Limits: about ten alerts of four kinds, so a first result can be right by chance (two kinds have four alerts each); made-up data; questions written by the author of the app; one embedding model. For an exact repeat a plain filter is enough: the embeddings are for questions in a person's own words.",
        ]
    return "\n".join(lines)


def finish(result: dict, scripted: bool) -> tuple[str, str]:
    text = report(result, scripted)
    data = {"summary": summarise(result), **result}
    saved = run_record.save_run(
        "similar_alerts",
        text,
        data,
        mode="a stand-in for the embedding model"
        if scripted
        else "ChromaDB's local embedding model",
        model=None,
        official=run_record.is_official(scripted=scripted, partial=False),
        official_files={
            "similar_alerts.md": text + "\n",
            "similar_alerts.json": json.dumps(data, indent=1, default=str),
        },
        reason="a scripted run" if scripted else "",
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fake",
        action="store_true",
        help="a stand-in for the embedding model: free, checks the pipeline, measures nothing",
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="the embedding model that ships with ChromaDB, on this computer (the first run downloads it)",
    )
    args = parser.parse_args()
    if args.fake == args.real:
        raise SystemExit(
            "Give exactly one of --fake (free, a stand-in) or --real (the local embedding model)."
        )
    if not case_memory.available():
        raise SystemExit(
            "ChromaDB is not installed. Add it first:  uv add chromadb\nNothing was run and no result file was written."
        )
    embed = case_memory.get_embedder("stand-in" if args.fake else "local")
    if args.real:
        try:
            embed(["a first text, to load the model"])
        except Exception as error:  # noqa: BLE001  the first use downloads the model: without the internet it cannot load
            raise SystemExit(
                f"The embedding model could not be loaded ({type(error).__name__}: {error}).\nThe first run downloads it and needs the internet once. Nothing was run and no result file was written."
            ) from None
    alerts = practice_alerts()
    if not alerts:
        raise SystemExit(
            "The practice year gave no alert: generate the practice data first (uv run python datasets/ebike/generate.py)."
        )
    text, note = finish(evaluate(alerts, embed, tempfile.mkdtemp()), scripted=args.fake)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
