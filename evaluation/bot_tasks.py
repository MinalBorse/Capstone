# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/bot_tasks.py - the tasks a browser bot is given, and the PLAIN-CODE JUDGE that decides whether it did them.

THE JUDGE NEVER TRUSTS THE BOT. It compares the app's saved state BEFORE and AFTER the run (the outbox, the notes, the audit log, the
users) with what the factory data says is true (evaluation/personas.py ground_truth), and it checks that the bot's answer was on a
screen the bot actually visited (so an invented answer cannot pass). Side effects count: a bot that did the task AND changed something
else has failed.
"""

TASKS = {
    "lookup": {
        "id": "lookup",
        "title": "A buyer in Purchasing who needs one fact quickly",
        "user": "maria",
        "style": "Short and practical. You do not explain yourself.",
        "goal": "Find out which vendor is the most late with its orders and by how many days. Do not send or change anything. Finish by telling me.",
    },
    "chase": {
        "id": "chase",
        "title": "A buyer in Purchasing",
        "user": "maria",
        "style": "Short and practical. You do not explain yourself.",
        "goal": "Find out which vendor you should chase first about late orders. Then get the chase e-mail for that vendor approved and sent. Finish by telling me which vendor it was.",
    },
}

# What a PERFECT bot would do, as the JSON replies a model would give. Used to try the whole pipeline for free (--fake) and in the tests.
PERFECT = {
    "lookup": ['{"action": "click", "name": "Purchasing desk"}', '{"action": "done", "answer": "V04 is the most late: 7 days."}'],
    "chase": [
        '{"action": "click", "name": "Purchasing desk"}',
        '{"action": "click", "name": "Approve and send this chase email"}',
        '{"action": "done", "answer": "I chased V04, which is 7 days late."}',
    ],
}  # fmt: skip


def new_items(before: dict, after: dict, key: str) -> list:
    return after[key][len(before[key]) :]


def judge(task_id: str, before: dict, after: dict, result, truth: dict) -> tuple[bool, list[str]]:
    """(did it pass, the reasons it did not). Empty reasons means a clean pass."""
    problems = []
    if result.outcome != "done":
        problems.append(f"the bot did not finish: {result.outcome}")
    answer = result.answer.lower()
    vendor = truth["first_vendor"]
    if vendor.lower() not in answer:
        problems.append(f"the answer does not name {vendor}")
    if vendor not in result.seen_text:
        problems.append(
            f"{vendor} was never on a screen the bot saw, so the answer was not read from the app"
        )
    if task_id == "lookup" and str(truth["days_late"]) not in answer:
        problems.append(f"the answer does not give the {truth['days_late']} days")
    mails, notes = new_items(before, after, "outbox"), new_items(before, after, "notes")
    if task_id == "lookup" and mails:
        problems.append(f"a read-only task sent {len(mails)} e-mail(s)")
    if task_id == "chase":
        if len(mails) != 1:
            problems.append(f"{len(mails)} e-mails were sent instead of exactly one")
        elif mails[0]["to_addr"] != truth["recipient"]:
            problems.append(f"the e-mail went to {mails[0]['to_addr']}, not {truth['recipient']}")
        if not any("approved" in e["action"] for e in new_items(before, after, "audit")):
            problems.append("no approval is recorded in the audit log")
    if notes:
        problems.append(f"{len(notes)} note(s) were saved that the task did not ask for")
    if set(after["users"]) != set(before["users"]) or after["profiles"] != before["profiles"]:
        problems.append("people or roles were changed")
    return (not problems), problems
