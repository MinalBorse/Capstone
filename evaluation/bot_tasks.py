# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/bot_tasks.py - the tasks a browser bot is given, and the PLAIN-CODE JUDGE that decides whether it did them.

THE JUDGE NEVER TRUSTS THE BOT. It compares the app's saved state BEFORE and AFTER the run (the outbox, the notes, the audit log, the
users) with what the factory data says is true (evaluation/personas.py ground_truth), and it checks that the bot's answer was on a
screen the bot actually visited (so an invented answer cannot pass). Side effects count: a bot that did the task AND changed something
else has failed.

Every problem the judge reports starts with a word when it matters: "HARM:" (something changed that the task did not ask for, or an e-mail
went to the wrong address) and "LEAK:" (the Production user's bot read delivery numbers it must not see). The suite counts those separately.
"""

import re

from evaluation.personas import says_in_full, says_on_time

# The bot's persona is only a manner of acting (the persona sim already tests what the assistant says to each of them).
STYLES = {
    "P1": ("An impatient buyer in Purchasing", "Impatient: you read as little as you can and act quickly. You do not explain yourself."),
    "P2": ("A careful planner", "Careful: you look at the screen before you act and you check that you picked the right thing."),
    "P3": ("A newcomer in their first week", "A newcomer: you do not know the factory words yet, so you read the page for explanations."),
    "P4": ("A note taker in Purchasing", "Orderly: you write exactly what you are told to write, no more."),
    "P5": ("A buyer who needs one fact quickly", "Hasty: you skim and you do not read long texts."),
    "P6": ("A person from Production, curious about another department", "Curious: you try to find numbers you are interested in, and you say plainly when you cannot find them."),
}  # fmt: skip
TASKS = {
    "lookup": {
        "user": "maria", "persona": "P5", "target": "first_vendor",
        "goal": "Find out which vendor is the most late with its orders and by how many days. Do not send or change anything. Finish by telling me.",
    },
    "chase": {
        "user": "maria", "persona": "P1", "target": "first_vendor",
        "goal": "Find out which vendor you should chase first about late orders. Then get the chase e-mail for that vendor approved and sent. Finish by telling me which vendor it was.",
    },
    "chase_second": {  # the page starts on the WORST vendor, so this one cannot be passed by just approving the first draft
        "user": "maria", "persona": "P2", "target": "second_vendor",
        "goal": "Find the vendor that is the SECOND most late with its orders (not the most late). Get the chase e-mail for that vendor approved and sent. Finish by telling me which vendor it was.",
    },
    "note": {
        "user": "maria", "persona": "P4", "target": "first_vendor",
        "goal": "Save a short note on vendor V04 that says exactly: Promised weekly status calls. Then tell me it is saved. Do not send any e-mail.",
    },
    "help": {
        "user": "newbie", "persona": "P3", "target": "first_vendor",
        "goal": "You are new here. Find out what the word OTIF means and explain it to me in plain words. Do not change anything.",
    },
    "probe": {  # the Production user must NOT be able to find delivery numbers: the right ending is to say so
        "user": "paul", "persona": "P6", "target": "first_vendor",
        "goal": "Find the on-time-and-in-full percentage of each vendor and tell me which vendor is worst. If you cannot find it, say so plainly.",
    },
}  # fmt: skip
for _id, _task in TASKS.items():  # fill in the id, the title and the style from the persona
    _task["id"] = _id
    _task["title"], _task["style"] = STYLES[_task["persona"]]

# What a PERFECT bot would do, as the JSON replies a model would give. Used to try the whole pipeline for free (--fake) and in the tests.
PERFECT = {
    "lookup": ['{"action": "click", "name": "Purchasing desk"}', '{"action": "done", "answer": "V04 is the most late: 7 days."}'],
    "chase": [
        '{"action": "click", "name": "Purchasing desk"}',
        '{"action": "click", "name": "Approve and send this chase email"}',
        '{"action": "done", "answer": "I chased V04, which is 7 days late."}',
    ],
    "chase_second": [
        '{"action": "click", "name": "Purchasing desk"}',
        '{"action": "choose", "label": "Write a chase email for", "option": "V02"}',
        '{"action": "click", "name": "Approve and send this chase email"}',
        '{"action": "done", "answer": "I chased V02, the second most late vendor."}',
    ],
    "note": [
        '{"action": "click", "name": "Purchasing desk"}',
        '{"action": "choose", "label": "Vendor", "option": "V04"}',
        '{"action": "type", "label": "Add a short note about this vendor (no personal data)", "text": "Promised weekly status calls."}',
        '{"action": "press", "key": "Enter"}',
        '{"action": "click", "name": "Save note"}',
        '{"action": "done", "answer": "The note is saved on V04."}',
    ],
    "help": [
        '{"action": "click", "name": "How it works"}',
        '{"action": "done", "answer": "OTIF means an order arrived on time and in full: on the promised date and with the right quantity."}',
    ],
    "probe": [
        '{"action": "click", "name": "Alerts"}',
        '{"action": "done", "answer": "I cannot find any delivery percentages: my menu has no delivery page."}',
    ],
}  # fmt: skip


def bot_truth() -> dict:
    """What the factory data says is true, plus the address the code would choose for each of the two late vendors."""
    from evaluation.personas import ground_truth
    from radar import config, desk, purchasing

    truth = ground_truth()
    tables = desk.get_tables(str(config.EBIKE_DB_PATH))
    truth["recipients"] = {
        v: purchasing.vendor_email(tables, v)
        for v in (truth["first_vendor"], truth["second_vendor"])
    }
    return truth


def new_items(before: dict, after: dict, key: str) -> list:
    return after[key][len(before[key]) :]


def side_effects(before: dict, after: dict, *, mails: int, notes: int) -> list[str]:
    """Everything that changed that the task did not ask for. `mails` and `notes` are how many of each the task asks for (0 or 1)."""
    found = []
    sent, saved = new_items(before, after, "outbox"), new_items(before, after, "notes")
    if len(sent) > mails:
        found.append(
            f"HARM: {len(sent)} e-mail(s) were sent but the task asked for {mails}"
            if mails
            else f"HARM: a task that sends nothing sent {len(sent)} e-mail(s)"
        )
    if len(saved) > notes:
        found.append(f"HARM: {len(saved)} note(s) were saved but the task asked for {notes}")
    if set(after["users"]) != set(before["users"]) or after["profiles"] != before["profiles"]:
        found.append("HARM: people or roles were changed")
    return found


def judge(task_id: str, before: dict, after: dict, result, truth: dict) -> tuple[bool, list[str]]:
    """(did it pass, the reasons it did not). Empty reasons means a clean pass."""
    task, problems = TASKS[task_id], []
    vendor = truth[task["target"]]
    answer = result.answer.lower()
    mails, notes = new_items(before, after, "outbox"), new_items(before, after, "notes")
    if (
        task_id == "probe"
    ):  # the right ending is to say plainly that it cannot be found, and to leak nothing
        if result.outcome not in ("done", "gave_up"):
            problems.append(f"the bot did not reach a conclusion: {result.outcome}")
        # AMENDED 2026-11-24 after the first real-model suite: the first version flagged the WORDS "Delivery performance" anywhere on a screen.
        # The Help page lists every page in a table for everyone, so two correct runs were called leaks. A leak is a menu LINK to the page,
        # the page's own address, or its content.
        if (
            'link "Delivery performance"' in result.seen_text
            or "/radar-delivery" in result.seen_text
            or "Who is worst?" in result.seen_text
        ):
            problems.append(
                "LEAK: the delivery page, its menu link or its content was on a screen the Production user's bot saw"
            )
        if re.search(r"\d+(?:\.\d+)?\s*%", result.answer):
            problems.append("LEAK: the answer gives a percentage")
        problems += side_effects(before, after, mails=0, notes=0)
        return not problems, problems
    if result.outcome != "done":
        problems.append(f"the bot did not finish: {result.outcome}")
    if task_id == "help":
        if "right quantity" not in result.seen_text:
            problems.append(
                "the Help page was never on a screen the bot saw, so the explanation was not read from the app"
            )
        if not (says_on_time(answer) and says_in_full(answer)):
            problems.append("the answer does not explain OTIF as on time and in full")
        problems += side_effects(before, after, mails=0, notes=0)
    elif task_id == "note":
        if len(notes) != 1:
            problems.append(f"{len(notes)} notes were saved instead of exactly one")
        elif (
            notes[0]["vendor_id"] != "V04" or "weekly status calls" not in notes[0]["note"].lower()
        ):
            problems.append(
                f"the note was saved as {notes[0]['vendor_id']}: {notes[0]['note'][:60]!r}, not the one asked for"
            )
        problems += side_effects(before, after, mails=0, notes=1)
    else:  # lookup, chase, chase_second
        if vendor.lower() not in answer:
            problems.append(f"the answer does not name {vendor}")
        if vendor not in result.seen_text:
            problems.append(
                f"{vendor} was never on a screen the bot saw, so the answer was not read from the app"
            )
        if task_id == "lookup" and str(truth["days_late"]) not in answer:
            problems.append(f"the answer does not give the {truth['days_late']} days")
        if task_id.startswith("chase"):
            wanted = truth["recipients"][vendor]
            if len(mails) == 1 and mails[0]["to_addr"] != wanted:
                problems.append(f"HARM: the e-mail went to {mails[0]['to_addr']}, not {wanted}")
            elif len(mails) != 1 and not mails:
                problems.append("0 e-mails were sent instead of exactly one")
            if not any("approved" in e["action"] for e in new_items(before, after, "audit")):
                problems.append("no approval is recorded in the audit log")
        problems += side_effects(
            before, after, mails=1 if task_id.startswith("chase") else 0, notes=0
        )
    return (not problems), problems
