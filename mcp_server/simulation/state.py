import json
from pathlib import Path

from mcp_server.simulation.scenario import scenario_state_overrides

# The pretend payment service. Nothing here touches a real system.

STATE_FILE = Path(__file__).resolve().parent.parent.parent / "storage" / "simulation_state.json"

DEFAULT_STATE = {
    "service": "payment-service",
    "pool_size": 20,
    "active_connections": 20,
    "db_max_connections": 100,
    "db_cpu_percent": 35,
}


def default_state() -> dict:
    """The starting numbers: the defaults, changed by the active scenario if there is one."""
    return {**DEFAULT_STATE, **scenario_state_overrides()}


def read_all() -> dict:
    """Return {'state': {...}, 'executions': {...}} from disk, or the starting numbers."""
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"state": default_state(), "executions": {}}


def write_all(data: dict) -> None:
    """Save state and execution records together in a single write."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_state() -> dict:
    """Return a copy of the current simulated state."""
    return dict(read_all()["state"])


def reset_state() -> None:
    """Put the pretend service back to its starting values."""
    if STATE_FILE.exists():
        STATE_FILE.unlink()