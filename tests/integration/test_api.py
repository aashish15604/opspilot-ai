import json
import time

import pytest
from fastapi.testclient import TestClient

from agent import graph as graph_module
from backend.main import app
from mcp_server.simulation.state import load_state
from mcp_server.tools.remediation import increase_pool_size

ENG = {"X-API-Key": "eng-key"}
VIEW = {"X-API-Key": "view-key"}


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


@pytest.fixture
def remediation_calls(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setenv("OPSPILOT_API_KEYS", "eng-key:alice:engineer,view-key:vera:viewer")
    monkeypatch.setenv("OPSPILOT_DB", str(tmp_path / "api.sqlite"))
    monkeypatch.setenv("OPSPILOT_REPLAY", "1")  # recorded diagnosis, no Gemini
    monkeypatch.setattr(graph_module, "AUDIT_FILE", tmp_path / "audit.jsonl")
    monkeypatch.setattr(graph_module, "Client", make_fake_client(calls))
    monkeypatch.setattr(graph_module, "TextContent", FakeText)
    return calls


@pytest.fixture
def client(remediation_calls):
    with TestClient(app) as c:  # entering the block runs startup
        yield c


# ---------- helpers ----------

def create(client) -> str:
    r = client.post("/incidents", headers=ENG, json={"description": "payment service returns HTTP 500 errors"})
    assert r.status_code == 202
    return r.json()["incident_id"]


def wait_for(client, incident_id, wanted, timeout=20):
    deadline = time.time() + timeout
    body = {}
    while time.time() < deadline:
        body = client.get(f"/incidents/{incident_id}", headers=ENG).json()
        if body.get("status") == wanted:
            return body
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {wanted}; last status: {body.get('status')}")


def waiting_incident(client):
    incident_id = create(client)
    body = wait_for(client, incident_id, "awaiting_approval")
    return incident_id, body["proposal"]["fingerprint"]


def decide_call(client, incident_id, fingerprint, decision, headers=ENG, **extra):
    return client.post(
        f"/incidents/{incident_id}/decision",
        headers=headers,
        json={"fingerprint": fingerprint, "decision": decision, **extra},
    )


# ---------- login and roles ----------

def test_health_needs_no_key(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_requests_without_a_key_are_refused(client):
    assert client.get("/incidents").status_code == 401
    assert client.post("/incidents", json={"description": "payment service is down"}).status_code == 401


def test_a_wrong_key_is_refused(client):
    assert client.get("/incidents", headers={"X-API-Key": "nope"}).status_code == 401


def test_a_viewer_can_look_but_cannot_create(client):
    assert client.get("/incidents", headers=VIEW).status_code == 200
    r = client.post("/incidents", headers=VIEW, json={"description": "payment service is down"})
    assert r.status_code == 403


def test_a_viewer_cannot_decide_and_the_proposal_keeps_waiting(client, remediation_calls):
    incident_id, fp = waiting_incident(client)
    assert decide_call(client, incident_id, fp, "approve", headers=VIEW).status_code == 403
    assert client.get(f"/incidents/{incident_id}", headers=VIEW).json()["status"] == "awaiting_approval"
    assert remediation_calls == []


# ---------- the investigation ----------

def test_a_new_incident_pauses_for_approval_and_changes_nothing(client, remediation_calls):
    incident_id, fp = waiting_incident(client)
    body = client.get(f"/incidents/{incident_id}", headers=VIEW).json()
    assert body["waiting_at"] == ["approval"]
    assert body["proposal"]["action"] == "increase_pool_size"
    assert len(fp) == 12
    assert load_state()["pool_size"] == 20
    assert remediation_calls == []


def test_the_incident_appears_in_the_list(client):
    incident_id, _ = waiting_incident(client)
    listed = client.get("/incidents", headers=VIEW).json()
    assert incident_id in [i["incident_id"] for i in listed]


def test_a_short_description_is_rejected(client):
    assert client.post("/incidents", headers=ENG, json={"description": "short"}).status_code == 422


# ---------- decisions ----------

def test_approve_executes_once_and_the_approver_comes_from_the_login(client, remediation_calls):
    incident_id, fp = waiting_incident(client)
    r = decide_call(client, incident_id, fp, "approve", approver="mallory")  # must be ignored
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "executed"
    assert body["decision"]["approver"] == "alice"
    assert load_state()["pool_size"] == 40
    assert len(remediation_calls) == 1


def test_reject_changes_nothing(client, remediation_calls):
    incident_id, fp = waiting_incident(client)
    r = decide_call(client, incident_id, fp, "reject")
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"
    assert load_state()["pool_size"] == 20
    assert remediation_calls == []


def test_a_wrong_fingerprint_is_refused_with_409(client, remediation_calls):
    incident_id, _ = waiting_incident(client)
    assert decide_call(client, incident_id, "WRONGFINGERPRINT", "approve").status_code == 409
    assert client.get(f"/incidents/{incident_id}", headers=ENG).json()["status"] == "awaiting_approval"
    assert remediation_calls == []


def test_a_second_decision_is_refused_with_409(client, remediation_calls):
    incident_id, fp = waiting_incident(client)
    assert decide_call(client, incident_id, fp, "approve").status_code == 200
    assert decide_call(client, incident_id, fp, "approve").status_code == 409
    assert len(remediation_calls) == 1


def test_only_approve_or_reject_are_valid_words(client):
    incident_id, fp = waiting_incident(client)
    assert decide_call(client, incident_id, fp, "yes").status_code == 422


# ---------- unknown things ----------

def test_unknown_incidents_return_404(client):
    assert client.get("/incidents/INC-NOPE", headers=ENG).status_code == 404
    assert decide_call(client, "INC-NOPE", "abc", "approve").status_code == 404


def test_a_malformed_incident_id_is_rejected(client):
    assert client.get("/incidents/bad_id", headers=ENG).status_code == 422


# ---------- audit trail ----------

def test_the_events_endpoint_returns_the_audit_trail_in_order(client):
    incident_id, fp = waiting_incident(client)
    decide_call(client, incident_id, fp, "approve")
    names = [e["event"] for e in client.get(f"/incidents/{incident_id}/events", headers=VIEW).json()]
    assert names == [
        "incident_reported",
        "incident_started",
        "investigation_finished",
        "proposal_ready",
        "decision_received",
        "execution_started",
        "execution_finished",
    ]

# ---------- who am I ----------

def test_me_returns_the_logged_in_user_but_never_the_key(client):
    assert client.get("/me", headers=ENG).json() == {"name": "alice", "role": "engineer"}
    assert client.get("/me", headers=VIEW).json() == {"name": "vera", "role": "viewer"}


def test_me_needs_a_valid_key(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"X-API-Key": "nope"}).status_code == 401

def test_the_list_shows_each_incident_description(client):
    incident_id, _ = waiting_incident(client)
    listed = client.get("/incidents", headers=VIEW).json()
    mine = next(i for i in listed if i["incident_id"] == incident_id)
    assert mine["description"] == "payment service returns HTTP 500 errors"

    # ---------- the simulated service ----------

def test_anyone_signed_in_can_see_the_simulated_pool(client, monkeypatch):
    monkeypatch.delenv("OPSPILOT_DEMO", raising=False)
    body = client.get("/simulation", headers=VIEW).json()
    assert body["pool_size"] == 20
    assert body["pool_at_maximum"] is True
    assert body["demo_mode"] is False


def test_the_reset_is_refused_outside_demo_mode(client, monkeypatch):
    monkeypatch.delenv("OPSPILOT_DEMO", raising=False)
    increase_pool_size(40, "setup-key")
    assert client.post("/simulation/reset", headers=ENG).status_code == 403
    assert load_state()["pool_size"] == 40


def test_a_viewer_cannot_reset_even_in_demo_mode(client, monkeypatch):
    monkeypatch.setenv("OPSPILOT_DEMO", "1")
    increase_pool_size(40, "setup-key")
    assert client.post("/simulation/reset", headers=VIEW).status_code == 403
    assert load_state()["pool_size"] == 40


def test_an_engineer_can_reset_in_demo_mode(client, monkeypatch):
    monkeypatch.setenv("OPSPILOT_DEMO", "1")
    increase_pool_size(40, "setup-key")
    r = client.post("/simulation/reset", headers=ENG)
    assert r.status_code == 200
    assert r.json()["pool_size"] == 20
    assert r.json()["demo_mode"] is True