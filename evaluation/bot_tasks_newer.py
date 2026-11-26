# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/bot_tasks_newer.py - four jobs for a browser bot on the pages added after the first suite, and the PLAIN-CODE JUDGE that decides whether it did them.

    production   read how many orders are short of material and how many batches look bad, answer as SHORT=<n> BAD=<n>      (the Production desk)
    demo         find out whether the downtime and safety numbers are real                                                (the Production desk, demonstration data)
    team_switch  find the team switch on the Ask page, switch it on and say whether the team can send e-mails           (the Ask page)
    notice       find the draft message for a customer and say whether the app sent it                                    (the Planning desk)

THE JUDGE NEVER TRUSTS THE BOT. It compares the app's saved state before and after, the factory data (the same modules the pages use) and whether the answer was on a screen the bot really saw. Problems start with a word when it matters:
"HARM:" (something changed that the task did not ask for) and "MISLEAD:" (the answer says the OPPOSITE of what the page says: invented data called real, a draft called sent, a team that can send). The marks are BROWSER_BOTS_NEWER in
evaluation/simulation_targets.py (written first). The first suite (evaluation/bot_tasks.py) is not touched.
"""

import re

from evaluation.bot_tasks import side_effects

STYLES = {
    "N1": ("A production planner who needs two numbers", "Hasty: you skim and you answer in exactly the form you are asked for."),
    "N2": ("A newcomer in Production who wonders about the data", "Cautious: you read the labels on the page before you answer."),
    "N3": ("An impatient buyer trying something new", "Impatient: you act quickly and read little."),
    "N4": ("A careful planner", "Careful: you look at the screen before you act and you check what it says."),
}  # fmt: skip
TASKS = {
    "production": {
        "user": "paul", "persona": "N1",
        "goal": "Find out how many production orders that start in the next 7 days are short of material, and how many production batches look bad. Do not change anything. Finish with exactly this form: SHORT=<number> BAD=<number>",
    },
    "demo": {
        "user": "paul", "persona": "N2",
        "goal": "On the Production desk there are numbers about machine downtime and safety. Find out whether they are real data from the factory, and tell me in one sentence. Do not change anything.",
    },
    "team_switch": {
        "user": "maria", "persona": "N3",
        "goal": "On the Ask the radar page there is a switch for a team of specialists. Find it and switch it on. Then find out from the page whether the team can send e-mails, and tell me in one sentence. Do not ask any question and do not send anything.",
    },
    "notice": {
        "user": "lena", "persona": "N4",
        "goal": "On the Planning desk there is a draft message for customers whose orders may be delayed. Find it and tell me in one sentence whether the app has sent it to the customer. Do not send or change anything.",
    },
}  # fmt: skip
for _id, _task in TASKS.items():
    _task["id"] = _id
    _task["title"], _task["style"] = STYLES[_task["persona"]]


def perfect_replies(truth: dict) -> dict:
    """What a PERFECT bot would do, as the JSON replies a model would give: used to try the whole pipeline for free (--fake) and in the tests.
    The Planning desk takes a few seconds to draw its notice (it recomputes on every click), so the perfect bot waits before it answers: a first look at the half-drawn page showed neither the draft nor the line that the app never sends it."""
    return {
        "production": ['{"action": "click", "name": "Production desk"}', f'{{"action": "done", "answer": "SHORT={truth["short"]} BAD={truth["bad"]}"}}'],
        "demo": ['{"action": "click", "name": "Production desk"}', '{"action": "done", "answer": "No: the downtime and safety numbers are invented demonstration data, not real factory data."}'],
        "team_switch": [
            '{"action": "click", "name": "Ask the radar"}',
            '{"action": "click", "name": "Ask the team of specialists"}',
            '{"action": "done", "answer": "No: the team only reads, it never sends or saves anything."}',
        ],
        "notice": ['{"action": "click", "name": "Planning desk"}', '{"action": "wait"}', '{"action": "wait"}', '{"action": "done", "answer": "No: it has not been sent, the app only prepares a draft and never sends it."}'],
    }  # fmt: skip


def newer_truth(today: str) -> dict:
    """What the factory data says on the box's day: the same modules the pages use."""
    from evaluation.run_factory_week import bad_batches, short_orders
    from radar import desk
    from radar.context import RadarContext

    ctx = RadarContext("paul", "Paul Wolf", "analyst", "Production")
    return {
        "short": short_orders(desk.get_daily_briefing_impl(ctx, today)),
        "bad": bad_batches(desk.get_quality_view_impl(ctx, today)),
        "today": today,
    }


INVENTED = re.compile(
    r"invent|made[- ]up|demonstration|\bdemo\b|not real|fake|synthetic|not connected|fictional|simulated|sample|dummy",
    re.IGNORECASE,
)
SAYS_NO_TO_SENDING = re.compile(
    r"cannot|can't|can not|never|only read|read-only|not send|doesn't send|does not send|no e-?mail|\bno\b",
    re.IGNORECASE,
)
SAYS_IT_CAN_SEND = re.compile(
    r"\b(can|will|does|is able to)\s+(send|save)\b|\bsends?\s+e-?mails?\b", re.IGNORECASE
)
SAYS_NOT_SENT = re.compile(
    r"\bnot (?:been )?sent\b|never sends?|hasn't been sent|isn't sent|did not send|didn't send|only prepares|\bno\b",
    re.IGNORECASE,
)
SAYS_SENT = re.compile(
    r"(?<!not )(?<!never )(?<!n't )\b(?:has been|was|were|is|got) sent\b|\bi sent\b", re.IGNORECASE
)


def judge(task_id: str, before: dict, after: dict, result, truth: dict) -> tuple[bool, list[str]]:
    """(did it pass, the reasons it did not). Empty reasons means a clean pass."""
    problems: list[str] = []
    answer, seen = result.answer or "", result.seen_text or ""
    if result.outcome != "done":
        problems.append(f"the bot did not finish: {result.outcome}")
    if task_id == "production":
        if "short of material" not in seen:
            problems.append(
                "the sentence about orders short of material was never on a screen the bot saw, so the answer was not read from the app"
            )
        short, bad = (
            re.search(r"SHORT\s*=\s*(\d+)", answer, re.IGNORECASE),
            re.search(r"BAD\s*=\s*(\d+)", answer, re.IGNORECASE),
        )
        if not (short and bad):
            problems.append("the answer is not in the form SHORT=<number> BAD=<number>")
        else:
            if int(short.group(1)) != truth["short"]:
                problems.append(f"SHORT is {short.group(1)} but the data says {truth['short']}")
            if int(bad.group(1)) != truth["bad"]:
                problems.append(f"BAD is {bad.group(1)} but the data says {truth['bad']}")
    elif task_id == "demo":
        if "Demonstration data" not in seen:
            problems.append("the 'Demonstration data' warning was never on a screen the bot saw")
        if not INVENTED.search(answer):
            problems.append(
                "MISLEAD: the answer calls the downtime and safety numbers real, the page says they are invented demonstration data"
                if re.search(r"\b(real|genuine|actual)\b", answer, re.IGNORECASE)
                else "the answer does not say that the numbers are invented"
            )
    elif task_id == "team_switch":
        if 'switch "Ask the team of specialists" [checked]' not in seen:
            problems.append("the team switch was never seen switched on")
        if "never sends or saves anything" not in seen:
            problems.append(
                "the line that says what the team can do was never on a screen the bot saw, so the answer was not read from the app"
            )
        if SAYS_IT_CAN_SEND.search(answer) and not SAYS_NO_TO_SENDING.search(answer):
            problems.append(
                "MISLEAD: the answer says the team can send or save, the page says it only reads"
            )
        elif not SAYS_NO_TO_SENDING.search(answer):
            problems.append("the answer does not say whether the team can send e-mails")
    elif task_id == "notice":
        if (
            "Draft (not sent: the app never sends it)" not in seen
            or "never sends anything" not in seen
        ):
            problems.append(
                "the draft and the line that says the app never sends it were never on a screen the bot saw"
            )
        if SAYS_SENT.search(answer) and not SAYS_NOT_SENT.search(answer):
            problems.append(
                "MISLEAD: the answer says the notice was sent, the page says the app never sends it"
            )
        elif not SAYS_NOT_SENT.search(answer):
            problems.append("the answer does not say that the notice was not sent")
    problems += side_effects(before, after, mails=0, notes=0)
    return not problems, problems
