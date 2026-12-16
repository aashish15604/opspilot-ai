import os
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from mcp import Client
from mcp.types import TextContent

from agent.investigator import investigate
from agent.schemas import Diagnosis

REMEDIATION_URL = "http://127.0.0.1:8002/mcp"  # only the execute node talks to this door
AUDIT_FILE = Path(__file__).resolve().parent.parent / "storage" / "audit.jsonl"
RECORDED = Path(__file__).resolve().parent.parent / "data" / "fixtures" / "recorded_diagnosis.json"


class ApprovalError(Exception):
    """An approval attempt that was refused."""


class IncidentState(TypedDict, total=False):
    incident_id: str
    incident: str
    diagnosis: dict | None
    trace: list
    proposal: dict
    decision: str
    decision_reason: str
    approver: str
    execution: dict
    status: str


def audit(event: str, incident_id: str, **data) -> None:
    """Append one line to the audit log (append-only)."""
    AUDIT_FILE.parent.mkdir(exist_ok=True)
    line = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        "incident_id": incident_id,
        **data,
    }
    with AUDIT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


# ---------- nodes ----------

async def investigate_node(state: IncidentState) -> dict:
    replay = os.environ.get("OPSPILOT_REPLAY") == "1"
    started = time.monotonic()
    if replay:  # test mode: reuse a recorded real diagnosis, no Gemini call
        recorded = json.loads(RECORDED.read_text(encoding="utf-8"))
        diagnosis = Diagnosis(**recorded).model_dump()
        out = {"diagnosis": diagnosis, "trace": [{"tool": "recorded_diagnosis"}]}
    else:
        out = await investigate(state["incident"])
    total = round(time.monotonic() - started, 1)
    model_seconds = [t["seconds"] for t in out.get("timings", []) if t["what"] == "model"]
    diagnosis = out["diagnosis"]
    audit(
        "investigation_finished",
        state["incident_id"],
        tools_used=[t["tool"] for t in out["trace"]],
        accepted=diagnosis is not None,
        replay=replay,
        total_seconds=total,
        model_calls=len(model_seconds),
        model_seconds=model_seconds,
    )
    return {"diagnosis": diagnosis, "trace": out["trace"]}


def after_investigate(state: IncidentState) -> str:
    diagnosis = state.get("diagnosis")
    if diagnosis is None:
        return "finish_failed"
    if diagnosis["proposed_action"] == "escalate_to_human":
        return "finish_escalated"
    return "propose"


def propose_node(state: IncidentState) -> dict:
    d = state["diagnosis"]
    core = {
        "incident_id": state["incident_id"],
        "action": d["proposed_action"],
        "new_pool_size": d["new_pool_size"],
        "root_cause": d["root_cause"],
    }
    fingerprint = hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:12]
    proposal = {
        "action": d["proposed_action"],
        "new_pool_size": d["new_pool_size"],
        "fingerprint": fingerprint,
        "idempotency_key": f"{state['incident_id']}:{fingerprint}:{d['proposed_action']}",
        "risks": d["risks"],
    }
    audit(
        "proposal_ready",
        state["incident_id"],
        fingerprint=fingerprint,
        action=proposal["action"],
        new_pool_size=proposal["new_pool_size"],
    )
    return {"proposal": proposal, "status": "awaiting_approval"}


def approval_node(state: IncidentState) -> dict:
    # This node restarts from its first line on resume, so it only asks and checks.
    # No side effects here.
    proposal = state["proposal"]
    answer = interrupt(
        {
            "incident_id": state["incident_id"],
            "proposal": proposal,
            "root_cause": state["diagnosis"]["root_cause"],
            "citations": state["diagnosis"]["citations"],
        }
    )

    def reject(reason: str, approver: str = "unknown") -> dict:
        return {"decision": "reject", "decision_reason": reason, "approver": approver}

    if not isinstance(answer, dict):
        return reject("malformed answer")
    approver = str(answer.get("approver", "")).strip()
    if not approver:
        return reject("no approver named")
    if answer.get("fingerprint") != proposal["fingerprint"]:
        return reject("stale proposal: fingerprint does not match", approver)
    if answer.get("decision") == "approve":
        return {"decision": "approve", "decision_reason": "approved by engineer", "approver": approver}
    return reject("rejected by engineer", approver)


def after_approval(state: IncidentState) -> str:
    return "execute" if state["decision"] == "approve" else "finish_rejected"  # fail closed


async def execute_node(state: IncidentState) -> dict:
    p = state["proposal"]
    incident_id = state["incident_id"]
    audit(
        "execution_started",
        incident_id,
        approver=state["approver"],
        idempotency_key=p["idempotency_key"],
        new_pool_size=p["new_pool_size"],
    )
    try:
        async with Client(REMEDIATION_URL) as client:
            result = await client.call_tool(
                "increase_pool_size",
                {"new_size": p["new_pool_size"], "idempotency_key": p["idempotency_key"]},
            )
        text = "".join(b.text for b in result.content if isinstance(b, TextContent))
        if result.is_error:
            execution = {"ok": False, "detail": text}
        else:
            execution = {"ok": True, "detail": json.loads(text)}
    except Exception as e:  # recorded, never hidden
        execution = {"ok": False, "detail": f"{type(e).__name__}: {str(e)[:300]}"}

    status = "executed" if execution["ok"] else "execution_failed"
    audit("execution_finished", incident_id, status=status, detail=execution["detail"])
    return {"execution": execution, "status": status}


def finish_failed_node(state: IncidentState) -> dict:
    audit("finished", state["incident_id"], status="investigation_failed")
    return {"status": "investigation_failed"}


def finish_escalated_node(state: IncidentState) -> dict:
    audit("finished", state["incident_id"], status="escalated")
    return {"status": "escalated"}


def finish_rejected_node(state: IncidentState) -> dict:
    audit(
        "finished",
        state["incident_id"],
        status="rejected",
        approver=state.get("approver"),
        reason=state.get("decision_reason"),
    )
    return {"status": "rejected"}


# ---------- graph ----------

def build_graph(checkpointer):
    b = StateGraph(IncidentState)
    b.add_node("investigate", investigate_node)
    b.add_node("propose", propose_node)
    b.add_node("approval", approval_node)
    b.add_node("execute", execute_node)
    b.add_node("finish_failed", finish_failed_node)
    b.add_node("finish_escalated", finish_escalated_node)
    b.add_node("finish_rejected", finish_rejected_node)

    b.add_edge(START, "investigate")
    b.add_conditional_edges(
        "investigate",
        after_investigate,
        {"finish_failed": "finish_failed", "finish_escalated": "finish_escalated", "propose": "propose"},
    )
    b.add_edge("propose", "approval")
    b.add_conditional_edges(
        "approval", after_approval, {"execute": "execute", "finish_rejected": "finish_rejected"}
    )
    for last in ("execute", "finish_failed", "finish_escalated", "finish_rejected"):
        b.add_edge(last, END)
    return b.compile(checkpointer=checkpointer)


# ---------- the gate: the only way to answer an approval ----------

def thread_config(incident_id: str) -> dict:
    return {"configurable": {"thread_id": incident_id}}  # one thread per incident


async def start_incident(graph, incident_id: str, incident_text: str) -> None:
    config = thread_config(incident_id)
    snapshot = await graph.aget_state(config)
    if snapshot.values:
        raise ValueError(f"incident {incident_id} already exists")
    audit("incident_started", incident_id)
    await graph.ainvoke(
        {"incident_id": incident_id, "incident": incident_text, "status": "investigating"}, config
    )


async def decide(graph, incident_id: str, fingerprint: str, decision: str, approver: str) -> None:
    """Called by our code (never by the AI) to answer a waiting approval."""
    approver = (approver or "").strip()

    def refuse(reason: str) -> None:
        audit("approval_refused", incident_id, reason=reason, approver=approver or "unknown")
        raise ApprovalError(reason)

    if decision not in ("approve", "reject"):
        refuse("decision must be exactly 'approve' or 'reject'")
    if not approver:
        refuse("an approver name is required")

    config = thread_config(incident_id)
    snapshot = await graph.aget_state(config)
    if snapshot.next != ("approval",):
        refuse("nothing is waiting for approval on this incident")
    if fingerprint != snapshot.values["proposal"]["fingerprint"]:
        refuse("stale or wrong fingerprint: it does not match the proposal now waiting")

    audit("decision_received", incident_id, decision=decision, approver=approver, fingerprint=fingerprint)
    await graph.ainvoke(
        Command(resume={"decision": decision, "fingerprint": fingerprint, "approver": approver}),
        config,
    )