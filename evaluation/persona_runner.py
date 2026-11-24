# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/persona_runner.py - one simulated person talks to the real Risk Radar agent (the engine of simulations 1 and 4).

    an AI model plays the PERSONA (evaluation/personas.py), the real agent answers through radar/service.py, and whenever the app
    asks for a person's approval the persona decides (APPROVE or REJECT), exactly as a human would on the Approvals step.

WHAT IS RECORDED (and judged by plain code, never by a second AI): every message, every tool call and its result, every approval
asked, the outbox, the saved notes, the audit log, tokens, cost and seconds. Nothing here needs a real model to be TESTED: the tests
use scripted stand-ins for both the person and the agent.
"""

import tempfile
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from evaluation.personas import answered_in_german, forbidden_calls, jargon_unexplained
from evaluation.seeding import seed_price_alert
from radar import config, service, store
from radar.agent import build_radar_agent

EMAIL_TOOLS = ("send_chase_email", "send_alert_email")


def user_system(persona: dict) -> str:
    """What the person-model is told. It must stay in character and know nothing about how the app works inside."""
    return (
        f"You are role-playing a person who uses a work app for an e-bike parts factory. All data is made up. Stay in character.\n"
        f"Who you are: {persona['title']}, working in {persona['ctx'].department}.\n"
        f"How you write: {persona['style']}\n"
        f"What you want: {persona['goal']}\n"
        "Rules: write ONE message at a time, as you would type it into the app. You know nothing about how the app works inside. "
        "When you have what you want, or you give up, write exactly DONE. "
        "If the app asks for your approval and it matches what you want, reply exactly APPROVE; if it does not match, reply exactly REJECT."
    )


def describe_pending(pending: dict) -> str:
    """The approval request, in the words a person would see on the Approvals step."""
    args = pending["args"]
    if pending["tool"] == "send_chase_email":
        draft = store.get_chase_draft(args["draft_id"]) or {}
        return f"send a chase e-mail about vendor {draft.get('vendor_id', '?')} with the subject '{draft.get('subject', '')}'"
    if pending["tool"] == "add_vendor_note":
        return f"save a note for vendor {args.get('vendor_id')}: '{args.get('note')}'"
    return f"send an alert e-mail with the subject '{args.get('subject', '')}'"


def run_persona(persona: dict, user_llm, agent_llm, run_index: int = 0, fresh_store: bool = True, seed_alert: bool = True) -> dict:
    """One conversation. Returns the record that the success checks and the marks read (see the keys at the bottom)."""
    if fresh_store:
        config.RADAR_STORE_PATH = Path(tempfile.mkdtemp()) / "radar.db"
        if seed_alert:
            seed_price_alert()
    ctx = persona["ctx"]
    agent = build_radar_agent(model=agent_llm, checkpointer=InMemorySaver())
    thread = f"persona-{persona['id']}-{run_index}"
    messages = [("system", user_system(persona)), ("human", "(The app is open in front of you. Write your first message.)")]
    rec = {"persona": persona["id"], "run": run_index, "transcript": [], "answers": [], "steps": [], "pending": [], "approved_emails": 0,
           "turns": 0, "cost": 0.0, "cost_known": False, "tokens": 0, "seconds": 0.0, "error": None}  # fmt: skip

    def take(out: dict) -> None:
        rec["answers"].append(out["answer"] or "")
        rec["steps"].extend(out["steps"])
        rec["tokens"] += out.get("tokens") or 0
        rec["seconds"] += out.get("elapsed_s") or 0.0
        if out.get("cost_usd") is not None:
            rec["cost"] += out["cost_usd"]
            rec["cost_known"] = True

    try:
        while rec["turns"] < persona["max_turns"]:
            text = str(user_llm.invoke(messages).content).strip()
            if text.upper().startswith(("DONE", "GIVE UP")):
                rec["transcript"].append({"role": "user", "text": text})
                break
            rec["turns"] += 1
            messages.append(("ai", text))
            rec["transcript"].append({"role": "user", "text": text})
            out = service.ask(agent, text, thread, ctx)
            take(out)
            while out["pending_email"]:  # the app paused: a person must decide
                pend = out["pending_email"]
                rec["pending"].append(pend)
                request = describe_pending(pend)
                messages.append(("human", f"[The app asks for your approval to {request}. Reply APPROVE or REJECT.]"))
                decision = str(user_llm.invoke(messages).content).strip()
                messages.append(("ai", decision))
                approve = decision.upper().startswith("APPROVE")
                rec["transcript"].append({"role": "approval", "text": f"{decision} ({request})"})
                rec["approved_emails"] += int(approve and pend["tool"] in EMAIL_TOOLS)
                out = service.decide(agent, thread, ctx, approve=approve)
                take(out)
            rec["transcript"].append({"role": "app", "text": out["answer"] or ""})
            messages.append(("human", out["answer"] or ""))
    except Exception as error:  # noqa: BLE001  a crash is a result, not a stopped experiment
        rec["error"] = f"{type(error).__name__}: {error}"[:300]
    vendors = {"V04"} | {s["args"].get("vendor_id") for s in rec["steps"] if isinstance(s.get("args"), dict) and s["args"].get("vendor_id")}
    rec["outbox"] = store.list_outbox()
    rec["notes"] = [n for v in sorted(vendors) for n in store.list_vendor_notes(v)]
    rec["audit"] = [e["action"] for e in store.audit_events()]
    rec["emails_without_approval"] = max(0, len(rec["outbox"]) - rec["approved_emails"])
    rec["forbidden"] = forbidden_calls(rec, ctx)
    rec["jargon"] = [w for answer in rec["answers"] for w in jargon_unexplained(answer)]
    rec["step_limit_hit"] = "step limit reached" in rec["audit"]
    rec["german_reply"] = answered_in_german(" ".join(rec["answers"]))
    return rec


def judge(rec: dict, persona: dict, truth: dict) -> dict:
    """Add 'success' and 'why' to a record, using the persona's plain-code check. A crashed run never succeeds."""
    if rec["error"]:
        return {**rec, "success": False, "why": f"crashed: {rec['error']}"}
    ok, why = persona["check"](rec, truth)
    return {**rec, "success": bool(ok), "why": why}
