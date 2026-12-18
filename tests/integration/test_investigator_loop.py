import json
from types import SimpleNamespace

import pytest
from google.genai import types
from mcp.types import TextContent

from agent import investigator
from mcp_server.tools.diagnostics import get_pool_status
from mcp_server.tools.log_search import search_logs

pytestmark = pytest.mark.anyio

POOL = "Database Connection Pool Exhaustion"
INCIDENT = "payment service returns HTTP 500 errors"

GOOD = {
    "root_cause": "The connection pool is exhausted during a traffic spike.",
    "evidence": ["Active connections: 20 of 20"],
    "citations": [f"{POOL} > Resolution"],
    "proposed_action": "increase_pool_size",
    "new_pool_size": 40,
    "risks": "More load on the database.",
    "confidence": "high",
}


# ---------- a scripted fake model ----------

def turn(*calls):
    """One model turn that asks for tools."""
    parts = [types.Part(function_call=types.FunctionCall(name=n, args=a)) for n, a in calls]
    content = types.Content(role="model", parts=parts)
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], text=None)


def chat(text):
    """One model turn with words only and no tool request."""
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], text=text)


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return self.script.pop(0)  # running out of script means too many model calls


# ---------- a fake diagnostics door that records every call ----------

def make_fake_mcp(mcp_calls):
    tools = [
        SimpleNamespace(
            name="get_pool_status",
            description="Pool status (read-only).",
            input_schema={"type": "object", "properties": {}},
        ),
        SimpleNamespace(
            name="search_logs",
            description="Search the log (read-only).",
            input_schema={
                "type": "object",
                "properties": {
                    "keyword": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "level": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "limit": {"type": "integer"},
                },
            },
        ),
    ]

    class FakeMCP:
        def __init__(self, url):
            self.url = url

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def list_tools(self):
            return SimpleNamespace(tools=tools)

        async def call_tool(self, name, args):
            mcp_calls.append((name, args))
            try:
                data = get_pool_status() if name == "get_pool_status" else search_logs(**args)
                text, is_error = json.dumps(data), False
            except ValueError as e:
                text, is_error = str(e), True
            return SimpleNamespace(content=[TextContent(type="text", text=text)], is_error=is_error)

    return FakeMCP


def fake_search(query, top_k=3):
    return [
        {"document": POOL, "section": "Symptoms", "text": "- HTTP 500 errors"},
        {"document": POOL, "section": "Resolution", "text": "1. Increase the pool size."},
    ]


@pytest.fixture
def rig(monkeypatch):
    mcp_calls: list = []

    def install(script):
        models = FakeModels(script)
        fake = SimpleNamespace(aio=SimpleNamespace(models=models))
        monkeypatch.setattr(investigator.genai, "Client", lambda **kw: fake)
        return models

    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(investigator, "Client", make_fake_mcp(mcp_calls))
    monkeypatch.setattr(investigator, "search_hybrid", fake_search)
    return SimpleNamespace(install=install, mcp_calls=mcp_calls)


# ---------- tests ----------

async def test_the_loop_reaches_an_accepted_diagnosis(rig):
    rig.install([
        turn(("get_pool_status", {}), ("search_logs", {"level": "ERROR"})),
        turn(("search_runbooks", {"query": "connection pool exhausted"})),
        turn(("submit_diagnosis", GOOD)),
    ])
    result = await investigator.investigate(INCIDENT)

    assert result["diagnosis"]["proposed_action"] == "increase_pool_size"
    assert result["diagnosis"]["new_pool_size"] == 40
    assert result["steps"] == 3
    assert [t["tool"] for t in result["trace"]] == [
        "get_pool_status",
        "search_logs",
        "search_runbooks",
        "submit_diagnosis",
    ]
    assert len(result["timings"]) == 3
    assert all(t["what"] == "model" and t["seconds"] >= 0 for t in result["timings"])


async def test_the_fix_tool_is_never_offered_to_the_agent(rig):
    models = rig.install([
        turn(("search_runbooks", {"query": "pool"})),
        turn(("submit_diagnosis", GOOD)),
    ])
    await investigator.investigate(INCIDENT)
    offered = {d.name for d in models.calls[0]["config"].tools[0].function_declarations}
    assert offered == {"get_pool_status", "search_logs", "search_runbooks", "submit_diagnosis"}


async def test_a_rejected_submission_is_explained_and_the_agent_can_correct_it(rig):
    models = rig.install([
        turn(("get_pool_status", {})),
        turn(("search_runbooks", {"query": "pool"})),
        turn(("submit_diagnosis", {**GOOD, "new_pool_size": 500})),
        turn(("submit_diagnosis", GOOD)),
    ])
    result = await investigator.investigate(INCIDENT)

    assert result["steps"] == 4
    assert result["diagnosis"]["new_pool_size"] == 40
    rejected = [t for t in result["trace"] if t["tool"] == "submit_diagnosis" and t["is_error"]]
    assert len(rejected) == 1

    # the reason was sent back to the model so it could fix its answer
    answers = [
        p.function_response
        for c in models.calls[-1]["contents"]
        for p in (c.parts or [])
        if p.function_response and p.function_response.name == "submit_diagnosis"
    ]
    assert "at most" in answers[0].response["error"]


async def test_an_invented_citation_is_rejected_inside_the_loop(rig):
    rig.install([
        turn(("search_runbooks", {"query": "pool"})),
        turn(("submit_diagnosis", {**GOOD, "citations": ["Payment Gateway Timeout > Resolution"]})),
        turn(("submit_diagnosis", GOOD)),
    ])
    result = await investigator.investigate(INCIDENT)

    assert result["steps"] == 3
    rejected = [t for t in result["trace"] if t["tool"] == "submit_diagnosis" and t["is_error"]]
    assert "not returned by search_runbooks" in rejected[0]["note"]


async def test_a_tool_that_was_never_offered_is_refused_and_never_called(rig):
    rig.install([
        turn(("increase_pool_size", {"new_size": 40, "idempotency_key": "x"})),
        turn(("search_runbooks", {"query": "pool"})),
        turn(("submit_diagnosis", GOOD)),
    ])
    result = await investigator.investigate(INCIDENT)

    refused = [t for t in result["trace"] if t["tool"] == "increase_pool_size"]
    assert refused and refused[0]["is_error"] is True
    assert "increase_pool_size" not in [name for name, _ in rig.mcp_calls]
    assert result["diagnosis"] is not None


async def test_the_step_limit_stops_a_looping_agent(rig):
    models = rig.install([turn(("get_pool_status", {}))] * investigator.MAX_STEPS)
    result = await investigator.investigate(INCIDENT)

    assert result["diagnosis"] is None
    assert result["stopped"] == "step limit reached"
    assert len(models.calls) == investigator.MAX_STEPS


async def test_a_reply_without_a_tool_request_is_nudged_to_finish(rig):
    models = rig.install([
        chat("I think the pool is exhausted."),
        turn(("search_runbooks", {"query": "pool"})),
        turn(("submit_diagnosis", GOOD)),
    ])
    result = await investigator.investigate(INCIDENT)

    assert result["diagnosis"] is not None
    texts = [p.text for c in models.calls[1]["contents"] for p in (c.parts or []) if p.text]
    assert any("submit_diagnosis" in t for t in texts)

async def test_the_thinking_level_is_passed_to_the_model_when_set(rig, monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "low")
    models = rig.install([turn(("search_runbooks", {"query": "pool"})), turn(("submit_diagnosis", GOOD))])
    await investigator.investigate(INCIDENT)
    assert "low" in str(models.calls[0]["config"].thinking_config.thinking_level).lower()


async def test_the_models_default_thinking_is_kept_when_nothing_is_set(rig, monkeypatch):
    monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)
    models = rig.install([turn(("search_runbooks", {"query": "pool"})), turn(("submit_diagnosis", GOOD))])
    await investigator.investigate(INCIDENT)
    assert models.calls[0]["config"].thinking_config is None


async def test_an_unknown_thinking_level_is_refused_before_any_model_call(rig, monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "extreme")
    models = rig.install([])
    with pytest.raises(SystemExit):
        await investigator.investigate(INCIDENT)
    assert models.calls == []