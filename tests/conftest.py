import pytest

from mcp_server.simulation import scenario
from mcp_server.simulation import state as sim_state


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def isolated_simulation_state(tmp_path, monkeypatch):
    """Every test gets its own fresh pretend service, never the real saved one."""
    monkeypatch.setattr(sim_state, "STATE_FILE", tmp_path / "simulation_state.json")
    monkeypatch.setattr(scenario, "ACTIVE_FILE", tmp_path / "active_scenario.txt")