# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/graph.py - the file intake as a LangGraph WITH A HUMAN STEP.

                         +---------------------------+
   START -> inspect_file -> propose -> validate -> human_review -> load_and_run_rules -> END
              |  refused     ^            |  problems?    |  reject / needs fix
              v              +------------+ (one retry)   v
             END                                         END

WHY A GRAPH AND NOT AN AGENT? (Sprint 3 Part 1: "if the next step is always predetermined, it is a pipeline")
    The steps are the same for every file: inspect, propose, validate, ask a person, load, run. Only ONE step
    needs an AI (propose). So this is a workflow with a human gate, not an agent that chooses tools.
    (Sprint 1/3 rule of thumb: use the simplest thing that works. Prompt engineering for the mapping,
    retrieval for hints, code for everything else.)

THE LANGGRAPH PARTS USED (Sprint 3 Parts 3 and 4)
    State            IntakeState, a TypedDict shared by all nodes (custom state, not only messages)
    Nodes            plain functions that return an update
    Conditional edge route_after_inspect and route_after_validate (the retry loop is a cycle)
    interrupt()      human_review PAUSES the graph and waits for a person (Part 4 stretch goal: "without
                     the HITL middleware, using interrupt() from LangGraph directly")
    Command          the person's answer is returned with Command(update=..., goto=...): update the state AND
                     choose the next node in one move (Part 2: Command is how a step writes state)
    Checkpointer     a paused graph must be saved so it can be resumed: pass one to build_intake_graph()
    Long-term memory an APPROVED mapping is remembered per file layout (radar/store.py), so next month's
                     file needs no AI call (Part 4: memory that survives new conversations)

NOTHING NUMPY OR DATAFRAME IN THE STATE: the checkpointer cannot save them (the lesson from the radar agent).
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from radar import store
from radar.intake import files, load, mapper, retrieval, rules, validate
from radar.intake.schema import TARGET_FIELDS, ColumnMapping, MappingProposal

MAX_AI_ATTEMPTS = 2  # one try, and one retry with feedback


class IntakeState(TypedDict, total=False):
    """The shared notebook of the intake graph."""

    filename: str  # the uploaded file's name
    raw: bytes  # the file's bytes
    user_id: str  # who uploaded it
    status: str  # inspected, rejected, approved, needs_fix, needs_date_decision, done
    error: str  # a plain message when the file is refused
    info: dict  # delimiter, encoding, rows, columns
    findings: dict  # formula cells, hidden instructions, personal columns
    profile: dict  # what the AI is allowed to see
    signature: str  # fingerprint of the headers
    proposal: dict  # the mapping proposal (MappingProposal as a dictionary)
    remembered: bool  # True if the proposal came from memory
    ai_note: str  # which source made the proposal
    attempts: int  # AI tries so far
    feedback: list  # problems found in an earlier proposal
    validation: dict  # the code's check of the proposal
    ambiguous_dates: list  # date fields that need a human choice
    mapping: dict  # the approved {field: column}
    date_choice: dict  # {field: dayfirst|monthfirst}
    report: dict  # what loading did
    alerts: list  # alerts the rules raised (as dictionaries)
    rules_run: list  # which rules ran


def build_profile(frame, findings: dict, embedder=None) -> dict:
    """What the AI may see: names, a few masked samples, a type guess and the top search candidates."""
    personal = set(findings["personal_columns"])
    columns = []
    for name in frame.columns:
        samples = files.sample_values(frame[name], name in personal)
        columns.append(
            {
                "name": name,
                "type": files.infer_type(samples),
                "samples": samples,
                "personal": name in personal,
                "candidates": [[f, s] for f, s in retrieval.candidates(name, samples, 3, embedder)],
            }
        )
    return {"columns": columns, "personal_columns": sorted(personal)}


def build_intake_graph(
    llm=None, checkpointer=None, variant: str = mapper.DEFAULT_VARIANT, embedder=None
):
    """Build the intake graph. llm=None means: no AI, use the retrieval-only fallback."""

    def inspect_file(state: IntakeState) -> dict:
        """Step 1 (code): read the file safely and find trouble."""
        try:
            frame, info = files.read_csv_safely(state["raw"])
        except files.IntakeError as error:
            return {"status": "rejected", "error": str(error)}
        findings = files.scan_for_trouble(frame)
        if findings["injection_headers"]:  # headers go to the AI, so hidden orders there are fatal
            return {
                "status": "rejected",
                "findings": findings,
                "error": "A column name contains instructions aimed at an AI. The file was refused for safety.",
            }
        clean = files.neutralise(frame, findings)
        return {
            "status": "inspected",
            "info": info,
            "findings": findings,
            "attempts": 0,
            "feedback": [],
            "profile": build_profile(clean, findings, embedder),
            "signature": files.header_signature(list(frame.columns)),
        }

    def route_after_inspect(state: IntakeState) -> str:
        return "propose" if state["status"] == "inspected" else "stop"

    def propose(state: IntakeState) -> dict:
        """Step 2 (the ONLY AI step): a remembered mapping, the AI, or the no-AI fallback."""
        attempts = state.get("attempts", 0) + 1
        remembered = store.get_mapping(state["signature"])
        names = [c["name"] for c in state["profile"]["columns"]]
        if remembered:  # the same file layout was approved before: no AI call
            by_column = {column: field for field, column in remembered.items()}
            proposal = MappingProposal(
                mappings=[
                    ColumnMapping(
                        source_column=n,
                        target_field=by_column.get(n),
                        confidence=1.0,
                        reason="remembered from an earlier approved upload",
                    )
                    for n in names
                ]
            )
            return {
                "proposal": proposal.model_dump(),
                "remembered": True,
                "attempts": attempts,
                "ai_note": "remembered mapping (no AI call)",
            }
        if llm is not None:
            try:
                proposal = mapper.propose_mapping(
                    state["profile"], llm, variant, state.get("feedback") or None
                )
                return {
                    "proposal": proposal.model_dump(),
                    "remembered": False,
                    "attempts": attempts,
                    "ai_note": f"AI, prompt variant {variant}",
                }
            except Exception as error:  # noqa: BLE001  any model, network or format problem: fall back, do not crash
                note = f"AI unavailable ({type(error).__name__}); used keyword matching"
        else:
            note = "no AI configured; used keyword matching"
        return {
            "proposal": mapper.deterministic_proposal(state["profile"]).model_dump(),
            "remembered": False,
            "attempts": attempts,
            "ai_note": note,
        }

    def validate_node(state: IntakeState) -> dict:
        """Step 3 (code): check the proposal. The AI's answer is never trusted as it is."""
        columns = [c["name"] for c in state["profile"]["columns"]]
        check = validate.validate_mapping(
            MappingProposal.model_validate(state["proposal"]), columns
        )
        frame, _ = files.read_csv_safely(state["raw"])
        ambiguous = [
            field
            for field, column in check["mapping"].items()
            if TARGET_FIELDS[field]["type"] == "date"
            and load.date_style(frame[column]) == "ambiguous"
        ]
        return {"validation": check, "ambiguous_dates": ambiguous, "feedback": check["problems"]}

    def route_after_validate(state: IntakeState) -> str:
        retry = (
            not state["validation"]["ok"]
            and state["attempts"] < MAX_AI_ATTEMPTS
            and not state.get("remembered")
            and llm is not None
            and "AI," in state.get("ai_note", "")
        )
        return "propose" if retry else "human_review"

    def human_review(state: IntakeState) -> Command:
        """Step 4: PAUSE. A person approves, edits or rejects. Nothing is loaded before this."""
        decision = interrupt(
            {  # the graph stops here and hands this to the page
                "filename": state.get("filename"),
                "info": state["info"],
                "findings": state["findings"],
                "columns": state["profile"]["columns"],
                "proposal": state["proposal"],
                "validation": state["validation"],
                "ambiguous_dates": state["ambiguous_dates"],
                "remembered": state.get("remembered", False),
                "ai_note": state.get("ai_note"),
            }
        )
        if decision.get("action") == "reject":
            return Command(
                update={"status": "rejected", "error": "The mapping was rejected by a person."},
                goto=END,
            )
        columns = [c["name"] for c in state["profile"]["columns"]]
        if decision.get("action") == "edit":  # the person changed the mapping
            check = validate.validate_mapping(None, columns, mapping=decision["mapping"])
        else:  # approve what the AI proposed
            check = state["validation"]
        if check["missing_required"] or any(
            p.startswith(("Column", "One column")) for p in check["problems"]
        ):
            return Command(update={"status": "needs_fix", "validation": check}, goto=END)
        return Command(
            update={
                "status": "approved",
                "mapping": check["mapping"],
                "date_choice": decision.get("date_choice", {}),
                "user_id": decision.get("approved_by", state.get("user_id", "unknown")),
            },
            goto="load_and_run_rules",
        )

    def load_and_run_rules(state: IntakeState) -> dict:
        """Step 5 (code): load with the approved mapping, run the rules, save the alerts, remember the mapping."""
        frame, _ = files.read_csv_safely(state["raw"])
        frame = files.neutralise(
            frame, state["findings"]
        )  # formulas and hidden orders stay blanked
        try:
            po, report = load.apply_mapping(frame, state["mapping"], state.get("date_choice"))
        except load.NeedsDecisionError as need:
            return {"status": "needs_date_decision", "error": str(need)}
        tag = rules.upload_tag(state["raw"])
        alerts, rules_run = rules.run_po_rules(po, tag)
        report["formula_cells_blanked"] = len(state["findings"]["formula_cells"])
        report["hidden_instruction_cells_blanked"] = len(state["findings"]["injection_cells"])
        saved = store.save_alerts(alerts)  # the page shows them with the factory alerts
        store.save_mapping(
            state["signature"], state["mapping"], state.get("user_id", "unknown")
        )  # memory
        store.log_event(
            state.get("user_id", "unknown"),
            "intake approved",
            f"{state.get('filename')}: {len(alerts)} alerts ({saved} new)",
        )
        return {
            "status": "done",
            "report": report,
            "alerts": [a.model_dump() for a in alerts],
            "rules_run": rules_run,
        }

    builder = StateGraph(IntakeState)
    builder.add_node("inspect_file", inspect_file)
    builder.add_node("propose", propose)
    builder.add_node("validate", validate_node)
    builder.add_node("human_review", human_review)
    builder.add_node("load_and_run_rules", load_and_run_rules)
    builder.add_edge(START, "inspect_file")
    builder.add_conditional_edges(
        "inspect_file", route_after_inspect, {"propose": "propose", "stop": END}
    )
    builder.add_edge("propose", "validate")
    builder.add_conditional_edges(
        "validate", route_after_validate, {"propose": "propose", "human_review": "human_review"}
    )
    builder.add_edge(
        "load_and_run_rules", END
    )  # human_review chooses its own next node with Command(goto=...)
    return builder.compile(checkpointer=checkpointer)
