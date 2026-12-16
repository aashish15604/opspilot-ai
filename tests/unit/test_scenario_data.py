import json
from pathlib import Path

import pytest

from mcp_server.simulation.scenario import SCENARIOS_DIR
from rag.chunking import chunk_all_runbooks

RUNBOOKS = Path(__file__).resolve().parents[2] / "data" / "runbooks"
NAMES = sorted(p.name for p in SCENARIOS_DIR.iterdir() if p.is_dir()) if SCENARIOS_DIR.exists() else []
TITLES = {c.document for c in chunk_all_runbooks(RUNBOOKS)}


def test_there_are_at_least_eight_scenarios():
    assert len(NAMES) >= 8


@pytest.mark.parametrize("name", NAMES)
def test_the_log_is_well_formed(name):
    lines = (SCENARIOS_DIR / name / "payment-service.log").read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        parts = line.split(" ", 4)
        assert len(parts) == 5 and parts[2] in {"INFO", "WARNING", "ERROR"}, line


@pytest.mark.parametrize("name", NAMES)
def test_the_state_is_whole_numbers_and_consistent(name):
    state = json.loads((SCENARIOS_DIR / name / "state.json").read_text(encoding="utf-8"))
    assert state and all(isinstance(v, int) for v in state.values())
    assert state.get("active_connections", 0) <= state.get("pool_size", 20)


@pytest.mark.parametrize("name", NAMES)
def test_the_expected_answer_is_complete_and_valid(name):
    exp = json.loads((SCENARIOS_DIR / name / "expected.json").read_text(encoding="utf-8"))
    assert len(exp["description"]) >= 10
    assert exp["expected_action"] in {"increase_pool_size", "escalate_to_human"}
    assert exp["expected_runbook"] is None or exp["expected_runbook"] in TITLES