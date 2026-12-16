import json

import pytest

from mcp_server.simulation import scenario
from mcp_server.simulation.state import load_state
from mcp_server.tools.diagnostics import get_pool_status
from mcp_server.tools.log_search import search_logs

LINE = "2026-12-13 10:00:00 INFO payment-service All good"


@pytest.fixture
def scenarios(tmp_path, monkeypatch):
    root = tmp_path / "scenarios"
    quiet = root / "quiet"
    quiet.mkdir(parents=True)
    (quiet / "payment-service.log").write_text(LINE + "\n", encoding="utf-8")
    overrides = {"pool_size": 40, "active_connections": 5, "db_cpu_percent": 90, "service": "hacked"}
    (quiet / "state.json").write_text(json.dumps(overrides), encoding="utf-8")
    (root / "nolog").mkdir()
    monkeypatch.setattr(scenario, "SCENARIOS_DIR", root)
    return root


def test_without_a_scenario_the_defaults_are_used():
    assert scenario.active_scenario() is None
    assert load_state()["pool_size"] == 20


def test_an_active_scenario_replaces_the_log(scenarios):
    scenario.set_active_scenario("quiet")
    assert search_logs()["lines"] == [LINE]
    assert search_logs(level="ERROR")["total_matches"] == 0


def test_an_active_scenario_changes_the_starting_numbers(scenarios):
    scenario.set_active_scenario("quiet")
    state = load_state()
    assert (state["pool_size"], state["active_connections"], state["db_cpu_percent"]) == (40, 5, 90)
    assert get_pool_status()["pool_at_maximum"] is False


def test_the_service_name_cannot_be_overridden(scenarios):
    scenario.set_active_scenario("quiet")
    assert load_state()["service"] == "payment-service"


def test_clearing_the_scenario_returns_to_the_defaults(scenarios):
    scenario.set_active_scenario("quiet")
    scenario.set_active_scenario(None)
    assert scenario.active_scenario() is None
    assert load_state()["pool_size"] == 20


@pytest.mark.parametrize("name", ["missing", "../quiet", "Quiet", "", "a/b"])
def test_unknown_or_unsafe_scenario_names_are_rejected(scenarios, name):
    with pytest.raises(ValueError):
        scenario.set_active_scenario(name)
    assert scenario.active_scenario() is None


def test_a_scenario_without_a_log_file_fails_clearly(scenarios):
    scenario.set_active_scenario("nolog")
    with pytest.raises(ValueError):
        search_logs()