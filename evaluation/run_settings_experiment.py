# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_settings_experiment.py - do model settings (temperature, reasoning effort) help? (Sprint 1, model settings; Capstone Case 7)

HOW TO RUN (a few dollars at most: every setting is run 3 times on 51 questions):
    uv run python evaluation/run_settings_experiment.py --model openai/gpt-6-luna
    uv run python evaluation/run_settings_experiment.py --local --model qwen2.5-7b-instruct

The decision rule was written before any run (evaluation/experiment_targets.py): a setting is ADOPTED only if the hard-case pass rate drops
by at most 2 points AND cost or time falls by at least 20 percent. Otherwise the default stays.
Every setting is run several times, because one run of a language model is noise. Result: evaluation/results/settings_experiment.md.
NOTHING here has been run with a real model yet; the tests use stand-in models.
Note: many newer models ignore temperature, and reasoning effort only applies to OpenRouter models that support it. A setting that does
nothing shows up as 'no difference', which is a result too.
"""

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation import run_toolcall_eval as ev  # noqa: E402
from evaluation.experiment_targets import SETTINGS  # noqa: E402
from evaluation.preflight import build, check_model  # noqa: E402
from evaluation.run_model_shortlist import ALL_CASES, run_model  # noqa: E402

RESULTS = PROJECT_ROOT / "evaluation" / "results"
GRID = [
    ("default (temperature 0)", {}),
    ("temperature 0.7", {"temperature": 0.7}),
    ("reasoning effort low", {"reasoning_effort": "low"}),
    ("reasoning effort high", {"reasoning_effort": "high"}),
]


def _mean(values):
    values = [v for v in values if v is not None]
    return None if not values else sum(values) / len(values)


def run_grid(model_for, repeats: int = 3, grid=GRID, cases=None) -> list[dict]:
    """model_for(settings) gives a model for one run. Returns one row per setting, aggregated over its repeats."""
    rows = []
    for name, settings in grid:
        runs = []
        for _ in range(repeats):
            llm = model_for(settings)
            results = run_model(lambda _case, llm=llm: llm, cases)
            hard = [r for r in results if r["tier"] == "hard"]
            runs.append(
                {
                    "hard": ev.summarise(hard)["pass_rate"],
                    "all": ev.summarise(results)["pass_rate"],
                    "summary": ev.summarise(results),
                }
            )
        hard_rates = [r["hard"] for r in runs if r["hard"] is not None]
        rows.append(
            {
                "setting": name,
                "repeats": repeats,
                "hard_mean": _mean(hard_rates),
                "hard_min": min(hard_rates) if hard_rates else None,
                "hard_max": max(hard_rates) if hard_rates else None,
                "all_mean": _mean([r["all"] for r in runs]),
                "seconds": _mean([r["summary"]["avg_seconds"] for r in runs]),
                "cost": _mean([r["summary"]["total_cost"] for r in runs]),
                "tokens": _mean([r["summary"]["avg_tokens"] for r in runs]),
            }
        )
    return rows


def saving(base, other):
    """How much less (as a share) `other` is than `base`. None if either is unknown or the base is 0."""
    if base is None or other is None or base == 0:
        return None
    return 1 - other / base


def decide(rows: list[dict], targets: dict = SETTINGS) -> dict:
    """Judge every non-default setting against the pre-registered rule. The first row is the default."""
    base, verdicts = rows[0], []
    for row in rows[1:]:
        drop = (
            None
            if base["hard_mean"] is None or row["hard_mean"] is None
            else (base["hard_mean"] - row["hard_mean"]) * 100
        )
        cost_saving, time_saving = (
            saving(base["cost"], row["cost"]),
            saving(base["seconds"], row["seconds"]),
        )
        best = max([s for s in (cost_saving, time_saving) if s is not None], default=None)
        reasons = []
        if row["repeats"] < targets["min_repeats"]:
            reasons.append(f"only {row['repeats']} repeats, needs {targets['min_repeats']}")
        if drop is None:
            reasons.append("quality unknown")
        elif drop > targets["max_hard_pass_drop_points"]:
            reasons.append(
                f"hard pass rate drops {drop:.1f} points (limit {targets['max_hard_pass_drop_points']:.0f})"
            )
        if best is None:
            reasons.append("cost and time unknown")
        elif best < 0:
            # A negative saving is a cost: the first real run printed "saves only -27%" (2026-12-01).
            reasons.append(
                f"saves nothing: {-best:.0%} dearer or slower at best (needs a saving of {targets['min_saving']:.0%})"
            )
        elif best < targets["min_saving"]:
            reasons.append(f"saves only {best:.0%} (needs {targets['min_saving']:.0%})")
        verdicts.append(
            {
                "setting": row["setting"],
                "adopt": not reasons,
                "drop": drop,
                "cost_saving": cost_saving,
                "time_saving": time_saving,
                "why_not": reasons,
                "best_saving": best,
            }
        )
    adopted = [v for v in verdicts if v["adopt"]]
    choice = max(adopted, key=lambda v: v["best_saving"])["setting"] if adopted else base["setting"]
    return {"verdicts": verdicts, "choice": choice, "changed": bool(adopted)}


def share(value) -> str:
    """A saving as a signed percentage, or n/a."""
    return "n/a" if value is None else f"{value:+.0%}"


def report(rows: list[dict], decision: dict, model: str, skipped: dict | None = None) -> str:
    def p(x):
        return ev.pct(x)

    lines = [
        f"# Model settings experiment ({model})",
        "",
        "Decision rule, written before the first run: adopt a setting only if the hard-case pass rate drops by at most 2 points AND cost or time falls by at least 20 percent.",
        "",
        "| Setting | Runs | Hard pass rate (mean, lowest to highest run) | All cases (mean) | Avg seconds | Avg cost per run | Avg tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        tokens = "n/a" if r["tokens"] is None else str(round(r["tokens"]))
        hard = f"{p(r['hard_mean'])} ({p(r['hard_min'])} to {p(r['hard_max'])})"
        lines.append(
            f"| {r['setting']} | {r['repeats']} | {hard} | {p(r['all_mean'])} | {ev.secs(r['seconds'])} | {ev.usd(r['cost'])} | {tokens} |"
        )
    lines += [
        "",
        "## Verdict per setting",
        "",
        "| Setting | Hard pass rate change | Cost saving | Time saving | Adopt? |",
        "|---|---|---|---|---|",
    ]
    for v in decision["verdicts"]:
        change = "n/a" if v["drop"] is None else f"{-v['drop']:+.1f} points"
        verdict = "**yes**" if v["adopt"] else "no: " + "; ".join(v["why_not"])
        lines.append(
            f"| {v['setting']} | {change} | {share(v['cost_saving'])} | {share(v['time_saving'])} | {verdict} |"
        )
    lines += [
        "",
        "## Decision",
        "",
        f"**{decision['choice']}**"
        + (
            " (a change from the default)."
            if decision["changed"]
            else ": no non-default setting met the rule, so the default stays."
        ),
    ]
    spread = [
        r
        for r in rows
        if r["hard_min"] is not None
        and r["hard_max"] is not None
        and (r["hard_max"] - r["hard_min"]) >= 0.10
    ]
    if spread:
        lines += [
            "",
            "Note: "
            + ", ".join(r["setting"] for r in spread)
            + " varied by 10 points or more between runs of the SAME setting, so differences smaller than that are noise.",
        ]
    if skipped:
        lines += ["", "## Settings that were not run", ""]
        lines += [
            f"- **{name}**: SKIPPED, the model could not answer a test question with this setting. `{problem}`"
            for name, problem in skipped.items()
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model", default="", help="the REAL model name (default: the model in .env)"
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument(
        "--local",
        action="store_true",
        help="the model runs on THIS computer (sets LLM_PROVIDER=local)",
    )
    args = parser.parse_args()
    if args.local:
        os.environ["LLM_PROVIDER"] = "local"
        if args.model:
            os.environ["LOCAL_MODEL"] = args.model
    from app.llm import get_llm

    model = None if args.local else (args.model or None)
    grid, skipped = [], {}
    for name, settings in GRID:  # one trivial question per setting, BEFORE the real runs
        problem = check_model(build(lambda settings=settings: get_llm(model, **settings)))
        if problem:
            skipped[name] = problem
        else:
            grid.append((name, settings))
    if not grid or grid[0][0] != GRID[0][0]:
        raise SystemExit(
            "The default setting could not answer a test question, so nothing was run and no result file was written.\n"
            + "\n".join(f"{n}: {p}" for n, p in skipped.items())
        )
    for name, problem in skipped.items():
        print(f"SKIPPED {name}: {problem}")
    rows = run_grid(
        lambda settings: get_llm(model, **settings),
        repeats=args.repeats,
        grid=grid,
        cases=ALL_CASES,
    )
    text = report(rows, decide(rows), args.model or "the model in .env", skipped)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "settings_experiment.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
