import json
from contextlib import asynccontextmanager

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from agent import graph as graph_module
from agent.graph import ApprovalError, build_graph, decide, start_incident, thread_config
from mcp_server.simulation.state import load_state
from mcp_server.tools.remediation import increase_pool_size

pytestmark = pytest.mark.anyio


# ---------- a fake remediation door that records every call ----------

class FakeText:
    def __init__(self, text):
        self.text = text


class FakeResult:
    def __init__(self, text, is_error=False):
        self.content = [FakeText(text)]
        self.is_error = is_error


def make_fake_client(calls):
    class FakeClient:
        def __init__(self, url):
            self.url = url

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def call_tool(self, name, args):
            calls.append((name, args))
            try:
                result = increase_pool_size(args["new_size"], args["idempotency_key"])
                return FakeResult(json.dumps(result))
            except ValueError as e:
                return FakeResult(f"Error executing tool {name}: {e}", True)

    return FakeClient


@pytest.fixture(autouse=True)
def remediation_calls(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setenv("OPSPILOT_REPLAY", "1")  # use the recorded diagnosis, no Gemini
    monkeypatch.setattr(graph_module, "AUDIT_FILE", tmp_path / "audit.jsonl")
    monkeypatch.setattr(graph_module, "Client", make_fake_client(calls))
    monkeypatch.setattr(graph_module, "TextContent", FakeText)
    return calls


# ---------- helpers ----------

@asynccontextmanager
async def open_graph(tmp_path):
    async with AsyncSqliteSaver.from_conn_string(str(tmp_path / "graph.sqlite")) as saver:
        yield build_graph(saver)


async def snapshot(graph, incident_id="INC-T1"):
    return await graph.aget_state(thread_config(incident_id))


async def start(graph, incident_id="INC-T1") -> str:
    await start_incident(graph, incident_id, "payment service returns HTTP 500")
    return (await snapshot(graph, incident_id)).values["proposal"]["fingerprint"]


def audit_events(tmp_path) -> list[str]:
    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["event"] for line in lines]


# ---------- tests ----------

async def test_start_pauses_at_approval_and_changes_nothing(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        await start(graph)
        snap = await snapshot(graph)
    assert snap.next == ("approval",)
    assert snap.values["status"] == "awaiting_approval"
    assert load_state()["pool_size"] == 20
    assert remediation_calls == []


async def test_approve_executes_exactly_once(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await decide(graph, "INC-T1", fp, "approve", "alice")
        snap = await snapshot(graph)
    assert snap.values["status"] == "executed"
    assert snap.values["approver"] == "alice"
    assert load_state()["pool_size"] == 40
    assert len(remediation_calls) == 1
    assert remediation_calls[0][1]["idempotency_key"] == f"INC-T1:{fp}:increase_pool_size"


async def test_reject_changes_nothing(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await decide(graph, "INC-T1", fp, "reject", "alice")
        snap = await snapshot(graph)
    assert snap.values["status"] == "rejected"
    assert snap.next == ()
    assert load_state()["pool_size"] == 20
    assert remediation_calls == []


async def test_wrong_fingerprint_is_refused_and_the_proposal_keeps_waiting(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        await start(graph)
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-T1", "WRONGFINGERPRINT", "approve", "alice")
        snap = await snapshot(graph)
    assert snap.next == ("approval",)
    assert load_state()["pool_size"] == 20
    assert remediation_calls == []
    assert "approval_refused" in audit_events(tmp_path)


async def test_a_second_decision_is_refused(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await decide(graph, "INC-T1", fp, "approve", "alice")
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-T1", fp, "approve", "alice")
    assert len(remediation_calls) == 1
    assert load_state()["pool_size"] == 40


@pytest.mark.parametrize("approver", ["", "   "])
async def test_an_approval_without_a_named_approver_is_refused(tmp_path, remediation_calls, approver):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-T1", fp, "approve", approver)
        snap = await snapshot(graph)
    assert snap.next == ("approval",)
    assert remediation_calls == []


@pytest.mark.parametrize("word", ["aprove", "APPROVE", "yes", ""])
async def test_only_the_exact_words_are_accepted(tmp_path, remediation_calls, word):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-T1", fp, word, "alice")
        snap = await snapshot(graph)
    assert snap.next == ("approval",)
    assert remediation_calls == []


async def test_deciding_on_an_unknown_incident_is_refused(tmp_path):
    async with open_graph(tmp_path) as graph:
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-NOPE", "abc", "approve", "alice")


async def test_starting_the_same_incident_twice_is_refused(tmp_path):
    async with open_graph(tmp_path) as graph:
        await start(graph)
        with pytest.raises(ValueError):
            await start(graph)


@pytest.mark.parametrize(
    "make_answer",
    [
        lambda fp: "approve",
        lambda fp: {"decision": "approve", "fingerprint": "stale", "approver": "x"},
        lambda fp: {"decision": "aprove", "fingerprint": fp, "approver": "x"},
        lambda fp: {"decision": "approve", "fingerprint": fp, "approver": " "},
    ],
    ids=["not_a_dict", "stale_fingerprint", "typo_decision", "blank_approver"],
)
async def test_the_approval_node_fails_closed_even_if_the_gate_is_bypassed(
    tmp_path, remediation_calls, make_answer
):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await graph.ainvoke(Command(resume=make_answer(fp)), thread_config("INC-T1"))
        snap = await snapshot(graph)
    assert snap.values["status"] == "rejected"
    assert remediation_calls == []
    assert load_state()["pool_size"] == 20


async def test_an_approval_for_one_incident_cannot_be_used_on_another(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        fp_a = await start(graph, "INC-A")
        fp_b = await start(graph, "INC-B")
        assert fp_a != fp_b
        with pytest.raises(ApprovalError):
            await decide(graph, "INC-B", fp_a, "approve", "alice")
    assert remediation_calls == []


async def test_escalation_never_reaches_approval(tmp_path, monkeypatch, remediation_calls):
    escalate = {
        "root_cause": "Evidence is unclear and matches no runbook.",
        "evidence": ["No clear errors in the logs"],
        "citations": ["Database Connection Pool Exhaustion > Overview"],
        "proposed_action": "escalate_to_human",
        "risks": "None. No change is proposed.",
        "confidence": "low",
    }
    path = tmp_path / "escalate.json"
    path.write_text(json.dumps(escalate), encoding="utf-8")
    monkeypatch.setattr(graph_module, "RECORDED", path)

    async with open_graph(tmp_path) as graph:
        await start_incident(graph, "INC-T9", "something odd")
        snap = await snapshot(graph, "INC-T9")
    assert snap.values["status"] == "escalated"
    assert snap.next == ()
    assert "proposal" not in snap.values
    assert remediation_calls == []


async def test_a_failed_execution_is_recorded_not_hidden(tmp_path, remediation_calls):
    increase_pool_size(40, "setup-key")  # pool is already 40, so proposing 40 must fail
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await decide(graph, "INC-T1", fp, "approve", "alice")
        snap = await snapshot(graph)
    assert snap.values["status"] == "execution_failed"
    assert snap.values["execution"]["ok"] is False
    assert "larger" in snap.values["execution"]["detail"]


async def test_the_audit_log_tells_the_whole_story(tmp_path, remediation_calls):
    async with open_graph(tmp_path) as graph:
        fp = await start(graph)
        await decide(graph, "INC-T1", fp, "approve", "alice")
    assert audit_events(tmp_path) == [
        "incident_started",
        "investigation_finished",
        "proposal_ready",
        "decision_received",
        "execution_started",
        "execution_finished",
    ]